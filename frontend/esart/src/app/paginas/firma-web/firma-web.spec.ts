import { HttpErrorResponse, provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, convertToParamMap, provideRouter } from '@angular/router';
import { Subject, of, throwError } from 'rxjs';

import { FirmaRealizada } from '../../nucleo/modelos/firma';
import { FirmaService } from '../../nucleo/servicios/firma.service';
import { FirmaWeb, ajustarUbicacion } from './firma-web';

describe('Firma web', () => {
  it('mantiene proporción física y límites aun en páginas horizontales', () => {
    const ubicacion = ajustarUbicacion({ pagina: 2, x: 0.9, y: 0.9, ancho: 0.6, alto: 0.1 }, 2);
    expect(ubicacion.pagina).toBe(2);
    expect((ubicacion.ancho * 2) / ubicacion.alto).toBeCloseTo(3);
    expect(ubicacion.x + ubicacion.ancho).toBeLessThanOrEqual(1);
    expect(ubicacion.y + ubicacion.alto).toBeLessThanOrEqual(1);
  });

  it('recibe la rúbrica automáticamente y abre el visor sin lienzo de dibujo', async () => {
    const pendiente = { estado: 'ABIERTA', numero: '001' };
    const png = 'data:image/png;base64,AAAA';
    const api = {
      resumenWeb: vi.fn()
        .mockReturnValueOnce(of(pendiente))
        .mockReturnValueOnce(throwError(() => new HttpErrorResponse({ status: 503 })))
        .mockReturnValueOnce(of({ ...pendiente, rubrica_png: png })),
    };
    await TestBed.configureTestingModule({
      imports: [FirmaWeb],
      providers: [
        provideRouter([]),
        {
          provide: ActivatedRoute,
          useValue: { snapshot: { paramMap: convertToParamMap({ solicitud: 's1' }) } },
        },
        { provide: FirmaService, useValue: api },
      ],
    }).compileComponents();
    vi.useFakeTimers();
    try {
      const fixture = TestBed.createComponent(FirmaWeb);
      const asistente = fixture.componentInstance;
      const ubicar = vi.spyOn(asistente as unknown as { ubicar(): Promise<void> }, 'ubicar').mockResolvedValue(undefined);
      fixture.detectChanges();
      await vi.advanceTimersByTimeAsync(1);
      fixture.detectChanges();
      expect(fixture.nativeElement.textContent).toContain('Escanee el código QR');
      expect(fixture.nativeElement.querySelectorAll('canvas')).toHaveLength(1);
      expect(ubicar).not.toHaveBeenCalled();
      await vi.advanceTimersByTimeAsync(2000);
      fixture.detectChanges();
      expect(fixture.nativeElement.textContent).toContain('Reintentando');
      expect(ubicar).not.toHaveBeenCalled();
      await vi.advanceTimersByTimeAsync(2000);
      expect(asistente['rubrica']()).toBe(png);
      expect(ubicar).toHaveBeenCalledOnce();
      await vi.advanceTimersByTimeAsync(2000);
      expect(api.resumenWeb).toHaveBeenCalledTimes(3);
    } finally {
      vi.useRealTimers();
    }
  });

  it('solicita el PDF como Blob, rechaza JSON con HTTP 200 y reintenta con la misma rúbrica', async () => {
    await TestBed.configureTestingModule({
      imports: [FirmaWeb],
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([]),
        {
          provide: ActivatedRoute,
          useValue: { snapshot: { paramMap: convertToParamMap({ solicitud: 's1' }) } },
        },
      ],
    }).compileComponents();
    vi.stubGlobal('Image', class {
      naturalWidth = 300;
      naturalHeight = 100;
      async decode(): Promise<void> {}
    });
    vi.useFakeTimers();
    try {
      const http = TestBed.inject(HttpTestingController);
      const fixture = TestBed.createComponent(FirmaWeb);
      const asistente = fixture.componentInstance;
      fixture.detectChanges();
      await vi.advanceTimersByTimeAsync(1);
      const rubrica = 'data:image/png;base64,AAAA';
      http.expectOne('/api/firma/solicitudes/s1/web').flush({
        estado: 'ABIERTA', rubrica_png: rubrica,
      });
      await vi.advanceTimersByTimeAsync(1);
      const peticion = http.expectOne('/api/firma/solicitudes/s1/pdf');
      expect(peticion.request.responseType).toBe('blob');
      peticion.flush(new Blob(['{"estado":"ok"}'], { type: 'application/json' }));
      await vi.advanceTimersByTimeAsync(1);
      expect(asistente['error']()).toContain('no es un PDF válido');
      expect(asistente['rubrica']()).toBe(rubrica);
      const reintento = asistente['ubicar']();
      await vi.advanceTimersByTimeAsync(1);
      http.expectOne('/api/firma/solicitudes/s1/pdf').flush(new Blob([], { type: 'application/pdf' }));
      await reintento;
      expect(asistente['error']()).toContain('está vacío');
      expect(asistente['rubrica']()).toBe(rubrica);
      http.verify();
    } finally {
      vi.useRealTimers();
      vi.unstubAllGlobals();
    }
  });

  it('requiere confirmar, permite reintentar el TOTP y evita el doble envío', async () => {
    const resultado = new Subject<FirmaRealizada>();
    const api = {
      resumenWeb: vi.fn(() =>
        of({
          estado: 'PENDIENTE',
          numero: '001',
          firmante: 'Firmante',
          texto_consentimiento: 'Acepto firmar',
        }),
      ),
      confirmarUbicacion: vi.fn()
        .mockReturnValueOnce(throwError(() => new HttpErrorResponse({
          status: 503,
          error: { error: { codigo: 'FIRMA_WEB_NO_DISPONIBLE', mensaje: 'Falta el componente PDF.' } },
        })))
        .mockReturnValueOnce(of({ confirmacion: 'ubicacion-confirmada' })),
      firmarWeb: vi
        .fn()
        .mockReturnValueOnce(
          throwError(
            () =>
              new HttpErrorResponse({
                status: 422,
                error: { error: { codigo: 'TOTP_INVALIDO', mensaje: 'Código incorrecto' } },
              }),
          ),
        )
        .mockReturnValueOnce(resultado),
    };
    await TestBed.configureTestingModule({
      imports: [FirmaWeb],
      providers: [
        provideRouter([]),
        {
          provide: ActivatedRoute,
          useValue: { snapshot: { paramMap: convertToParamMap({ solicitud: 's1' }) } },
        },
        { provide: FirmaService, useValue: api },
      ],
    }).compileComponents();
    const fixture = TestBed.createComponent(FirmaWeb);
    fixture.detectChanges();
    const asistente = fixture.componentInstance;
    asistente['ocupado'].set(false);
    asistente['paso'].set(2);
    asistente['anchoVista'].set(600);
    asistente['rubrica'].set('data:image/png;base64,rubrica');
    const hoja = (fixture.nativeElement as HTMLElement).querySelector('canvas')!.parentElement!;
    vi.spyOn(hoja, 'getBoundingClientRect').mockReturnValue({ width: 600, height: 600 } as DOMRect);
    const puntero = (x: number, y: number) =>
      ({
        button: 0, pointerId: 1, clientX: x, clientY: y, stopPropagation() {},
        currentTarget: { setPointerCapture() {} },
      }) as unknown as PointerEvent;
    asistente['empezarMovimiento'](puntero(0, 0));
    asistente['mover'](puntero(60, -60));
    asistente['terminarMovimiento'](puntero(60, -60));
    expect(asistente['ubicacion']().x).toBeCloseTo(0.5);
    expect(asistente['ubicacion']().y).toBeCloseTo(0.6);
    asistente['empezarMovimiento'](puntero(0, 0), true);
    asistente['mover'](puntero(30, 0));
    asistente['terminarMovimiento'](puntero(30, 0));
    const colocada = asistente['ubicacion']();
    expect(colocada.ancho).toBeCloseTo(0.35);
    asistente['ampliar'](0.25);
    expect(asistente['ubicacion']()).toEqual(colocada);
    asistente['codigo'].set('123456');
    asistente['acepto'].set(true);
    asistente['firmar']();
    expect(api.firmarWeb).not.toHaveBeenCalled();
    asistente['confirmar']();
    expect(asistente['paso']()).toBe(2);
    expect(asistente['error']()).toBe('Falta el componente PDF.');
    expect(asistente['ubicacion']()).toEqual(colocada);
    asistente['confirmar']();
    expect(asistente['paso']()).toBe(3);
    asistente['firmar']();
    expect(asistente['paso']()).toBe(3);
    expect(asistente['error']()).toBe('Código incorrecto');
    expect(asistente['codigo']()).toBe('');
    expect(asistente['ubicacion']()).toEqual(colocada);
    asistente['codigo'].set('345678');
    asistente['firmar']();
    asistente['firmar']();
    expect(api.confirmarUbicacion).toHaveBeenCalledTimes(2);
    expect(api.firmarWeb).toHaveBeenCalledTimes(2);
    expect(api.firmarWeb).toHaveBeenLastCalledWith(
      's1',
      'ubicacion-confirmada',
      '345678',
      true,
    );
    resultado.next({ estado: 'APROBADA', codigo_verificacion: 'F-PRUEBA' });
    fixture.detectChanges();
    expect((fixture.nativeElement as HTMLElement).textContent).toContain(
      'Documento firmado correctamente',
    );
  });
});
