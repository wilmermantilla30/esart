import { Component, DestroyRef, ElementRef, inject, isDevMode, signal, viewChild } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { ActivatedRoute, RouterLink } from '@angular/router';
import type { PDFDocumentLoadingTask, PDFDocumentProxy, PDFWorker, RenderTask } from 'pdfjs-dist';
import { exhaustMap, firstValueFrom, from, takeWhile, timeout, timer } from 'rxjs';

import { leerErrorApi } from '../../nucleo/modelos/error-api';
import { ResumenFirmaWeb, UbicacionFirma } from '../../nucleo/modelos/firma';
import { FirmaService, consultarFirma } from '../../nucleo/servicios/firma.service';

const PROPORCION_RUBRICA = 3;
const limitar = (valor: number, minimo: number, maximo: number) =>
  Math.min(maximo, Math.max(minimo, valor));

export function ajustarUbicacion(
  ubicacion: UbicacionFirma,
  proporcionPagina: number,
  ancho = ubicacion.ancho,
  proporcionRubrica = PROPORCION_RUBRICA,
): UbicacionFirma {
  const factor = proporcionPagina / proporcionRubrica;
  const maximo = Math.min(0.8, 0.8 / factor);
  const anchoAjustado = limitar(ancho, Math.min(0.05, maximo), maximo);
  const alto = anchoAjustado * factor;
  return {
    pagina: ubicacion.pagina,
    x: limitar(ubicacion.x, 0, 1 - anchoAjustado),
    y: limitar(ubicacion.y, 0, 1 - alto),
    ancho: anchoAjustado,
    alto,
  };
}

const MENSAJES_CARGA = {
  rubrica: 'No fue posible recuperar la rúbrica recibida.',
  descarga: 'No fue posible descargar el PDF. Vuelva a intentarlo.',
  vacio: 'El PDF recibido está vacío.',
  invalido: 'El archivo recibido no es un PDF válido.',
  visor: 'No fue posible inicializar el visor PDF. Vuelva a intentarlo.',
  pagina: 'No fue posible mostrar la página del PDF. Vuelva a intentarlo.',
};

type EtapaCarga = keyof typeof MENSAJES_CARGA;

async function validarPdf(archivo: Blob): Promise<void> {
  if (!archivo.size) throw new Error('vacio');
  const tipo = archivo.type.split(';', 1)[0].trim();
  const cabecera = new TextDecoder().decode(await archivo.slice(0, 1024).arrayBuffer());
  if ((tipo && tipo !== 'application/pdf') || !/%PDF-\d\.\d/.test(cabecera)) {
    throw new Error('invalido');
  }
}

@Component({
  selector: 'esart-firma-web',
  imports: [RouterLink],
  templateUrl: './firma-web.html',
})
export class FirmaWeb {
  private readonly api = inject(FirmaService);
  private readonly destruir = inject(DestroyRef);
  private readonly id = inject(ActivatedRoute).snapshot.paramMap.get('solicitud') ?? '';
  private readonly vista = viewChild.required<ElementRef<HTMLCanvasElement>>('vista');
  private readonly visor = viewChild.required<ElementRef<HTMLElement>>('visor');
  private readonly hoja = viewChild.required<ElementRef<HTMLElement>>('hoja');
  private documento?: PDFDocumentProxy;
  private cargaPdf?: PDFDocumentLoadingTask;
  private procesoPdf?: { puerto: Worker; worker: PDFWorker };
  private render?: RenderTask;
  private secuencia = 0;
  private confirmacion = '';
  private proporcionRubrica = PROPORCION_RUBRICA;
  private movimiento?: {
    id: number;
    x: number;
    y: number;
    inicial: UbicacionFirma;
    cambiar: boolean;
  };

  protected readonly pasos = [
    'Recibir rúbrica',
    'Ubicar firma',
    'Verificar identidad',
    'Finalizar firma',
  ];
  protected readonly resumen = signal<ResumenFirmaWeb | null>(null);
  protected readonly paso = signal(1);
  protected readonly ocupado = signal(true);
  protected readonly cargandoPagina = signal(false);
  protected readonly error = signal('');
  protected readonly reconectando = signal(false);
  protected readonly rubrica = signal('');
  protected readonly ubicacion = signal<UbicacionFirma>({
    pagina: 1,
    x: 0.4,
    y: 0.7,
    ancho: 0.3,
    alto: 0.1,
  });
  protected readonly paginas = signal(0);
  protected readonly anchoVista = signal(0);
  protected readonly proporcionPagina = signal(1);
  protected readonly zoom = signal(1);
  protected readonly codigo = signal('');
  protected readonly acepto = signal(false);
  protected readonly referencia = signal('');
  protected readonly firmada = signal(false);

  constructor() {
    this.consultarResumen();
    this.destruir.onDestroy(() => {
      this.secuencia++;
      this.render?.cancel();
      this.liberarPdf();
    });
  }

  protected consultarResumen(): void {
    this.ocupado.set(true);
    this.error.set('');
    timer(0, 2000)
      .pipe(
        exhaustMap(() =>
          consultarFirma(this.api.resumenWeb(this.id), () => {
            this.ocupado.set(false);
            this.reconectando.set(true);
          }),
        ),
        takeWhile((resumen) => !resumen.rubrica_png && ['PENDIENTE', 'ABIERTA'].includes(resumen.estado), true),
        takeUntilDestroyed(this.destruir),
      )
      .subscribe({
        next: (resumen) => {
          this.reconectando.set(false);
          this.resumen.set(resumen);
          this.ocupado.set(false);
          if (resumen.estado === 'APROBADA') {
            this.paso.set(4);
            this.firmada.set(true);
          } else if (!['PENDIENTE', 'ABIERTA'].includes(resumen.estado)) {
            this.error.set('La solicitud venció o ya no está disponible.');
          } else if (resumen.rubrica_png) {
            this.rubrica.set(resumen.rubrica_png);
            void this.ubicar();
          }
        },
        error: (error: unknown) => {
          this.reconectando.set(false);
          this.fallarCarga('rubrica', error);
          this.ocupado.set(false);
        },
      });
  }

  protected disponible(): boolean {
    return ['PENDIENTE', 'ABIERTA'].includes(this.resumen()?.estado ?? '');
  }

  protected async ubicar(): Promise<void> {
    if (!this.rubrica() || this.ocupado()) return;
    this.error.set('');
    this.paso.set(2);
    this.ocupado.set(true);
    let etapa: EtapaCarga = 'rubrica';
    try {
      const imagen = new Image();
      imagen.src = this.rubrica();
      await imagen.decode();
      if (this.destruir.destroyed) return;
      if (!imagen.naturalWidth || !imagen.naturalHeight) throw new Error();
      this.proporcionRubrica = imagen.naturalWidth / imagen.naturalHeight;
      if (!this.documento) {
        etapa = 'descarga';
        const archivo = await firstValueFrom(
          this.api.pdfWeb(this.id).pipe(timeout(15000), takeUntilDestroyed(this.destruir)),
        );
        etapa = 'invalido';
        await validarPdf(archivo.contenido);
        const data = await archivo.contenido.arrayBuffer();
        etapa = 'visor';
        const pdfjs = await import('pdfjs-dist/legacy/build/pdf.mjs');
        if (this.destruir.destroyed) return;
        const puerto = new Worker(new URL('./firma-pdf.worker', import.meta.url), { type: 'module' });
        const worker = pdfjs.PDFWorker.create({ port: puerto });
        this.procesoPdf = { puerto, worker };
        const falloWorker = new Promise<never>((_, rechazar) => {
          puerto.addEventListener('error', () => rechazar(new Error('worker')), { once: true });
        });
        this.cargaPdf = pdfjs.getDocument({
          data,
          worker,
          standardFontDataUrl: new URL('pdfjs/standard_fonts/', document.baseURI).href,
          useWasm: false,
        });
        this.documento = await firstValueFrom(
          from(Promise.race([this.cargaPdf.promise, falloWorker])).pipe(
            timeout(15000),
            takeUntilDestroyed(this.destruir),
          ),
        );
        this.paginas.set(this.documento.numPages);
      }
      await this.mostrarPagina();
    } catch (error: unknown) {
      if (!this.destruir.destroyed) {
        this.liberarPdf();
        this.paso.set(1);
        this.fallarCarga(etapa, error);
      }
    } finally {
      this.ocupado.set(false);
    }
  }

  private liberarPdf(): void {
    const carga = this.cargaPdf;
    const proceso = this.procesoPdf;
    const abierta = !!this.documento;
    this.cargaPdf = undefined;
    this.procesoPdf = undefined;
    this.documento = undefined;
    const cerrarWorker = () => {
      proceso?.worker.destroy();
      proceso?.puerto.terminate();
    };
    if (abierta && carga) {
      void carga.destroy().catch(() => undefined).finally(cerrarWorker);
    } else {
      cerrarWorker();
    }
  }

  private fallarCarga(etapa: EtapaCarga, error: unknown): void {
    const { estadoHttp, codigo } = leerErrorApi(error);
    const tipo = error instanceof Error ? error.name : 'Desconocido';
    if (isDevMode()) console.warn('FIRMA_WEB_CARGA', { etapa, tipo, estadoHttp });
    if (estadoHttp === 401) {
      this.error.set('Su sesión de ESART venció. Inicie sesión para continuar.');
    } else if (estadoHttp === 403 || estadoHttp === 404) {
      this.error.set('La solicitud de firma no está disponible para su usuario.');
    } else if (estadoHttp === 409 || estadoHttp === 410 || codigo === 'SOLICITUD_CERRADA') {
      this.error.set('La solicitud de firma venció o ya no está disponible.');
    } else if (etapa === 'invalido' && error instanceof Error && error.message === 'vacio') {
      this.error.set(MENSAJES_CARGA.vacio);
    } else if (tipo === 'InvalidPDFException' || tipo === 'PasswordException') {
      this.error.set(MENSAJES_CARGA.invalido);
    } else {
      this.error.set(MENSAJES_CARGA[etapa]);
    }
  }

  protected async mostrarPagina(): Promise<void> {
    if (!this.documento) return;
    const secuencia = ++this.secuencia;
    this.render?.cancel();
    this.cargandoPagina.set(true);
    this.error.set('');
    try {
      const pagina = await this.documento.getPage(this.ubicacion().pagina);
      if (secuencia !== this.secuencia) return;
      const original = pagina.getViewport({ scale: 1 });
      const ancho = Math.min(740, this.visor().nativeElement.clientWidth || 560) * this.zoom();
      const densidad = Math.min(window.devicePixelRatio || 1, 2);
      const viewport = pagina.getViewport({ scale: (ancho * densidad) / original.width });
      const canvas = this.vista().nativeElement;
      canvas.width = Math.ceil(viewport.width);
      canvas.height = Math.ceil(viewport.height);
      this.anchoVista.set(ancho);
      this.proporcionPagina.set(original.width / original.height);
      this.ubicacion.update((actual) => ajustarUbicacion(actual, this.proporcionPagina(), actual.ancho, this.proporcionRubrica));
      this.render = pagina.render({ canvas, viewport });
      await this.render.promise;
    } catch (error: unknown) {
      if (secuencia === this.secuencia) {
        this.anchoVista.set(0);
        this.fallarCarga('pagina', error);
      }
    } finally {
      if (secuencia === this.secuencia) this.cargandoPagina.set(false);
    }
  }

  protected navegar(salto: number): void {
    const pagina = limitar(this.ubicacion().pagina + salto, 1, this.paginas());
    if (pagina === this.ubicacion().pagina) return;
    this.ubicacion.update((actual) => ({ ...actual, pagina }));
    void this.mostrarPagina();
  }

  protected ampliar(delta: number): void {
    this.zoom.update((actual) => limitar(actual + delta, 0.75, 2.5));
    void this.mostrarPagina();
  }

  protected empezarMovimiento(evento: PointerEvent, cambiar = false): void {
    if (evento.button !== 0 || this.movimiento || this.ocupado()) return;
    evento.stopPropagation();
    (evento.currentTarget as HTMLElement).setPointerCapture(evento.pointerId);
    this.movimiento = {
      id: evento.pointerId,
      x: evento.clientX,
      y: evento.clientY,
      inicial: this.ubicacion(),
      cambiar,
    };
  }

  protected mover(evento: PointerEvent): void {
    const movimiento = this.movimiento;
    if (!movimiento || movimiento.id !== evento.pointerId || this.paso() !== 2 || this.ocupado())
      return;
    const caja = this.hoja().nativeElement.getBoundingClientRect();
    const dx = (evento.clientX - movimiento.x) / caja.width;
    const dy = (evento.clientY - movimiento.y) / caja.height;
    const { inicial } = movimiento;
    this.ubicacion.set(
      movimiento.cambiar
        ? ajustarUbicacion(inicial, this.proporcionPagina(), inicial.ancho + dx, this.proporcionRubrica)
        : ajustarUbicacion(
            { ...inicial, x: inicial.x + dx, y: inicial.y + dy },
            this.proporcionPagina(),
            inicial.ancho,
            this.proporcionRubrica,
          ),
    );
  }

  protected terminarMovimiento(evento: PointerEvent): void {
    if (evento.pointerId === this.movimiento?.id) this.movimiento = undefined;
  }

  protected moverTeclado(evento: KeyboardEvent): void {
    const dx = evento.key === 'ArrowLeft' ? -0.01 : evento.key === 'ArrowRight' ? 0.01 : 0;
    const dy = evento.key === 'ArrowUp' ? -0.01 : evento.key === 'ArrowDown' ? 0.01 : 0;
    if (!dx && !dy) return;
    evento.preventDefault();
    this.ubicacion.update((actual) =>
      ajustarUbicacion({ ...actual, x: actual.x + dx, y: actual.y + dy }, this.proporcionPagina(), actual.ancho, this.proporcionRubrica),
    );
  }

  protected cambiarTamano(valor: number): void {
    this.ubicacion.update((actual) => ajustarUbicacion(actual, this.proporcionPagina(), valor, this.proporcionRubrica));
  }

  protected confirmar(): void {
    if (this.paso() !== 2 || !this.anchoVista() || this.cargandoPagina() || this.ocupado()) return;
    this.movimiento = undefined;
    this.ocupado.set(true);
    this.error.set('');
    this.api
      .confirmarUbicacion(this.id, this.ubicacion())
      .pipe(timeout(15000), takeUntilDestroyed(this.destruir))
      .subscribe({
        next: ({ confirmacion }) => {
          this.confirmacion = confirmacion;
          this.paso.set(3);
          this.ocupado.set(false);
        },
        error: (error: unknown) => {
          const respuesta = leerErrorApi(error);
          if (respuesta.codigo === 'DATOS_INVALIDOS') {
            this.error.set('La ubicación o el tamaño de la rúbrica no son válidos. Ajuste la selección.');
          } else if (respuesta.estadoHttp === 401) {
            this.error.set('Su sesión de ESART venció. Inicie sesión para continuar.');
          } else if (respuesta.codigo === 'ERROR_INTERNO' && respuesta.estadoHttp === 0) {
            this.error.set('No fue posible confirmar la ubicación. Vuelva a intentarlo.');
          } else {
            this.error.set(respuesta.mensaje);
          }
          this.ocupado.set(false);
        },
      });
  }

  protected anterior(): void {
    if (this.ocupado()) return;
    this.confirmacion = '';
    this.codigo.set('');
    this.error.set('');
    this.paso.update((paso) => paso - 1);
  }

  protected firmar(): void {
    if (
      this.paso() !== 3 ||
      this.ocupado() ||
      !this.confirmacion ||
      !this.acepto() ||
      !/^\d{6}$/.test(this.codigo())
    )
      return;
    this.paso.set(4);
    this.ocupado.set(true);
    this.error.set('');
    const codigo = this.codigo();
    this.codigo.set('');
    this.api
      .firmarWeb(this.id, this.confirmacion, codigo, this.acepto())
      .pipe(takeUntilDestroyed(this.destruir))
      .subscribe({
        next: (resultado) => {
          this.confirmacion = '';
          this.rubrica.set('');
          this.referencia.set(resultado.codigo_verificacion);
          this.firmada.set(true);
          this.ocupado.set(false);
        },
        error: (error: unknown) => {
          this.paso.set(leerErrorApi(error).codigo === 'UBICACION_NO_CONFIRMADA' ? 2 : 3);
          this.fallar(error);
        },
      });
  }

  protected async descargar(): Promise<void> {
    if (this.ocupado()) return;
    this.ocupado.set(true);
    this.error.set('');
    let etapa: EtapaCarga = 'descarga';
    try {
      const { nombre, contenido } = await firstValueFrom(
        this.api.pdfWeb(this.id, true).pipe(timeout(15000), takeUntilDestroyed(this.destruir)),
      );
      etapa = 'invalido';
      await validarPdf(contenido);
      if (this.destruir.destroyed) return;
      etapa = 'descarga';
      const enlace = document.createElement('a');
      const url = URL.createObjectURL(contenido);
      try {
        enlace.href = url;
        enlace.download = nombre;
        enlace.click();
      } finally {
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      }
    } catch (error: unknown) {
      if (!this.destruir.destroyed) this.fallarCarga(etapa, error);
    } finally {
      this.ocupado.set(false);
    }
  }

  private fallar(error: unknown): void {
    this.error.set(leerErrorApi(error).mensaje);
    this.ocupado.set(false);
  }
}
