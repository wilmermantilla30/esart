import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { RespuestaVerificacion } from '../../../nucleo/modelos/verificacion';
import { VerificarArtillero } from './verificar-artillero';

const APTO_POR_VENCER: RespuestaVerificacion = {
  artillero: {
    numero_documento: '9900000004',
    nombre_completo: 'Diana Carolina Ruiz Pardo',
    grado: 'SS',
    categoria: 'SUBOFICIAL',
    unidad_militar: { sigla: 'SIM-ESART', nombre: 'Escuela de Artillería (simulado)' },
    estado_servicio: 'ACTIVO',
  },
  resultado: 'APTO',
  fecha_verificacion: '2026-11-16T17:00:00Z',
  criterios: [
    { descripcion: 'Estado de servicio activo', tipo: 'OBLIGATORIO', cumple: true, detalle: null, motivo: null },
    { descripcion: 'Curso habilitante aprobado (SACLI o SACME)', tipo: 'ALTERNATIVO', cumple: false, detalle: null, motivo: 'No tiene curso SACLI o SACME aprobado.' },
    { descripcion: 'Reentrenamiento vigente', tipo: 'ALTERNATIVO', cumple: true, detalle: 'Vigente hasta el 16-dic-2026 (faltan 30 días).', motivo: null },
  ],
  motivos: [],
  alerta: 'El reentrenamiento vence el 16-dic-2026 (faltan 30 días). Planee el próximo reentrenamiento.',
  cursos: [],
  historial_academico: [],
  reentrenamientos: [
    { numero_certificado: 'SIM-CERT-9900000004', tipo: 'OBUS', calibre: '105MM', fecha_expedicion: '2025-12-16', fecha_vencimiento: '2026-12-16', estado: 'POR_VENCER' },
  ],
};

describe('VerificarArtillero', () => {
  let fixture: ComponentFixture<VerificarArtillero>;
  let pagina: HTMLElement;
  let backend: HttpTestingController;

  beforeEach(async () => {
    TestBed.configureTestingModule({
      imports: [VerificarArtillero],
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    });
    fixture = TestBed.createComponent(VerificarArtillero);
    pagina = fixture.nativeElement as HTMLElement;
    backend = TestBed.inject(HttpTestingController);
    await fixture.whenStable();
  });

  afterEach(() => backend.verify());

  async function verificar(cedula: string) {
    const campo = pagina.querySelector<HTMLInputElement>('#cedula')!;
    campo.value = cedula;
    campo.dispatchEvent(new Event('input'));
    pagina.querySelector('form')!.dispatchEvent(new Event('submit'));
    await fixture.whenStable();
  }

  it('no consulta con una cédula inválida', async () => {
    await verificar('abc');
    backend.expectNone(() => true);
    expect(pagina.textContent).toContain('Escriba solo números');
  });

  it('muestra APTO, la alerta de vencimiento y los criterios', async () => {
    await verificar('9.900.000.004');
    backend.expectOne('/api/verificar/artillero/9.900.000.004').flush(APTO_POR_VENCER);
    await fixture.whenStable();

    expect(pagina.textContent).toContain('Diana Carolina Ruiz Pardo');
    expect(pagina.textContent).toContain('APTO');
    expect(pagina.querySelector('[role="status"]')?.textContent).toContain('Planee el próximo reentrenamiento');
    expect(pagina.textContent).toContain('Basta con uno');
    expect(pagina.textContent).toContain('No tiene curso SACLI o SACME aprobado.');
    expect(pagina.textContent).toContain('SIM-CERT-9900000004');
  });

  it('muestra HABILITADO con las iniciales cuando es APTO', async () => {
    await verificar('9.900.000.004');
    backend.expectOne('/api/verificar/artillero/9.900.000.004').flush(APTO_POR_VENCER);
    await fixture.whenStable();
    expect(pagina.textContent).toContain('HABILITADO');
    expect(pagina.textContent).not.toContain('NO HABILITADO');
    expect(pagina.textContent).toContain('DC');
  });

  it('muestra NO HABILITADO con los motivos del servidor', async () => {
    await verificar('9.900.000.004');
    backend.expectOne('/api/verificar/artillero/9.900.000.004').flush({
      ...APTO_POR_VENCER,
      resultado: 'NO_APTO',
      motivos: ['Reprobó Topografía (2,80) en CAPINTE 2025'],
      alerta: null,
    });
    await fixture.whenStable();
    expect(pagina.textContent).toContain('NO HABILITADO');
    expect(pagina.textContent).toContain('Reprobó Topografía (2,80) en CAPINTE 2025');
  });

  it('muestra el mensaje del servidor si no existe el militar', async () => {
    await verificar('1111111111');
    backend
      .expectOne('/api/verificar/artillero/1111111111')
      .flush(
        { error: { codigo: 'ARTILLERO_NO_ENCONTRADO', mensaje: 'No se encontró un militar con esa cédula.', detalle: null } },
        { status: 404, statusText: 'Not Found' },
      );
    await fixture.whenStable();
    expect(pagina.querySelector('[role="alert"]')?.textContent).toContain('No se encontró un militar con esa cédula.');
  });

  describe('Generar documento', () => {
    async function verificado() {
      await verificar('9.900.000.004');
      backend.expectOne('/api/verificar/artillero/9.900.000.004').flush(APTO_POR_VENCER);
      await fixture.whenStable();
    }

    it('ofrece diploma, oficio remisorio y certificación', async () => {
      await verificado();
      const opciones = [...pagina.querySelectorAll<HTMLOptionElement>('#tipo-documento option')];
      expect(opciones.map((o) => o.value)).toEqual([
        'DIPLOMA',
        'OFICIO_REMISORIO',
        'CERTIFICACION',
      ]);
      expect(opciones.map((o) => o.textContent?.trim())).toEqual([
        'Diploma',
        'Oficio remisorio',
        'Certificación',
      ]);
    });

    it('pide el PDF con la cédula consultada y la opción elegida, y lo descarga', async () => {
      await verificado();
      const crearUrl = vi.fn(() => 'blob:documento');
      const revocar = vi.fn();
      Object.assign(URL, { createObjectURL: crearUrl, revokeObjectURL: revocar });
      const clic = vi
        .spyOn(HTMLAnchorElement.prototype, 'click')
        .mockImplementation(() => undefined);

      const selector = pagina.querySelector<HTMLSelectElement>('#tipo-documento')!;
      selector.value = 'OFICIO_REMISORIO';
      selector.dispatchEvent(new Event('change'));
      const boton = [...pagina.querySelectorAll('button')].find((b) =>
        b.textContent?.includes('Generar documento'),
      )!;
      boton.click();
      await fixture.whenStable();

      const peticion = backend.expectOne(
        '/api/verificar/artillero/9.900.000.004/documento?tipo=OFICIO_REMISORIO',
      );
      expect(peticion.request.responseType).toBe('blob');
      peticion.flush(new Blob(['%PDF-1.4'], { type: 'application/pdf' }), {
        headers: {
          'Content-Disposition': "attachment; filename*=UTF-8''oficio_remisorio_9900000004.pdf",
        },
      });
      await fixture.whenStable();

      expect(crearUrl).toHaveBeenCalled();
      expect(clic).toHaveBeenCalled();
      expect(revocar).toHaveBeenCalledWith('blob:documento');
      clic.mockRestore();
    });

    it('muestra el mensaje del backend cuando el documento no aplica (diploma sin curso)', async () => {
      await verificado();
      const selector = pagina.querySelector<HTMLSelectElement>('#tipo-documento')!;
      selector.value = 'DIPLOMA';
      selector.dispatchEvent(new Event('change'));
      [...pagina.querySelectorAll('button')]
        .find((b) => b.textContent?.includes('Generar documento'))!
        .click();
      await fixture.whenStable();

      const cuerpo = JSON.stringify({
        error: {
          codigo: 'DOCUMENTO_NO_DISPONIBLE',
          mensaje: 'El artillero no tiene cursos aprobados: no se puede expedir un diploma.',
          detalle: null,
        },
      });
      backend
        .expectOne('/api/verificar/artillero/9.900.000.004/documento?tipo=DIPLOMA')
        .flush(new Blob([cuerpo], { type: 'application/json' }), {
          status: 409,
          statusText: 'Conflict',
        });
      await new Promise((resolver) => setTimeout(resolver, 0));
      await fixture.whenStable();

      expect(pagina.textContent).toContain('no se puede expedir un diploma');
    });
  });
});
