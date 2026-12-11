import { HttpErrorResponse, HttpResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { EMPTY, Observable, TimeoutError, catchError, map, throwError, timeout } from 'rxjs';

import {
  CandidatoFirmante,
  EstadoSolicitud,
  FirmaRealizada,
  FirmanteAutorizado,
  ResumenFirmaMovil,
  ResumenFirmaWeb,
  SolicitudFirmaCreada,
  TipoFirmable,
  UbicacionFirma,
} from '../modelos/firma';
import { ClienteApiService, PREFIJO_API } from './cliente-api.service';
import { ArchivoDescargado, nombreDesdeCabecera } from './parametros.service';

/** Mantiene el sondeo activo ante errores de conexión o fallos temporales del servidor. */
export function consultarFirma<T>(peticion: Observable<T>, avisar: () => void): Observable<T> {
  return peticion.pipe(
    timeout(10000),
    catchError((error: unknown) => {
      if (
        error instanceof TimeoutError ||
        (error instanceof HttpErrorResponse && (error.status === 0 || error.status === 408 ||
          error.status === 429 || error.status === 502 || error.status === 503 || error.status === 504))
      ) {
        avisar();
        return EMPTY;
      }
      return throwError(() => error);
    }),
  );
}

/** Ruta pública de la página de firma en el celular (la que abre el QR). */
export const RUTA_FIRMA_MOVIL = 'firma';

/**
 * Firma desde el celular. Las rutas /firma usan la sesión del PC (permisos en el backend);
 * las /firma-movil solo el token del QR y el TOTP del firmante.
 */
@Injectable({ providedIn: 'root' })
export class FirmaService {
  private readonly api = inject(ClienteApiService);

  firmantes(tipo: TipoFirmable): Observable<FirmanteAutorizado[]> {
    return this.api.obtener<FirmanteAutorizado[]>('/firma/firmantes', {}, { tipo });
  }

  /** Usuarios que se pueden autorizar (requiere FIRMA_DOCUMENTOS crear). */
  candidatos(): Observable<CandidatoFirmante[]> {
    return this.api.obtener<CandidatoFirmante[]>('/firma/candidatos');
  }

  /** Autoriza a un usuario como firmante de un tipo de documento, con su cargo. */
  autorizar(usuarioId: number, tipo: TipoFirmable, cargo: string): Observable<unknown> {
    return this.api.enviar('/firma/autorizaciones', {
      usuario_id: usuarioId,
      tipo,
      cargo: cargo.trim(),
    });
  }

  solicitar(
    cedula: string,
    tipo: TipoFirmable,
    autorizacionId: string,
  ): Observable<SolicitudFirmaCreada> {
    return this.api.enviar<SolicitudFirmaCreada>('/firma/solicitudes', {
      cedula: cedula.trim(),
      tipo,
      autorizacion_id: autorizacionId,
    });
  }

  estado(solicitudId: string): Observable<EstadoSolicitud> {
    return this.api.obtener<EstadoSolicitud>(
      `/firma/solicitudes/${encodeURIComponent(solicitudId)}`,
    );
  }

  resumenWeb(id: string): Observable<ResumenFirmaWeb> {
    return this.api.obtener<ResumenFirmaWeb>(`/firma/solicitudes/${encodeURIComponent(id)}/web`);
  }

  pdfWeb(id: string, firmado = false): Observable<ArchivoDescargado> {
    const ruta = `/firma/solicitudes/${encodeURIComponent(id)}/pdf${firmado ? '?firmado=true' : ''}`;
    return this.api.descargarArchivo(ruta).pipe(
      map((respuesta) => ({
        nombre: nombreDesdeCabecera(respuesta.headers.get('Content-Disposition'), 'documento.pdf'),
        contenido: respuesta.body ?? new Blob(),
      })),
    );
  }

  confirmarUbicacion(id: string, ubicacion: UbicacionFirma): Observable<{ confirmacion: string }> {
    return this.api.enviar(`/firma/solicitudes/${encodeURIComponent(id)}/ubicacion`, ubicacion);
  }

  firmarWeb(id: string, confirmacion: string, codigo: string, acepto: boolean) {
    return this.api.enviar<FirmaRealizada>(`/firma/solicitudes/${encodeURIComponent(id)}/firmar`, {
      confirmacion,
      codigo_totp: codigo,
      acepto,
    });
  }

  /** PDF firmado (versión actual del documento guardado). */
  descargarFirmado(documentoId: string): Observable<ArchivoDescargado> {
    return this.api
      .descargarArchivo(`/verificar/documentos/${encodeURIComponent(documentoId)}/archivo`)
      .pipe(
        map((respuesta: HttpResponse<Blob>) => ({
          nombre: nombreDesdeCabecera(
            respuesta.headers.get('Content-Disposition'),
            'documento_firmado.pdf',
          ),
          contenido: respuesta.body ?? new Blob(),
        })),
      );
  }

  // --- Celular (sin sesión) ---

  abrir(token: string): Observable<ResumenFirmaMovil> {
    return this.api.obtener<ResumenFirmaMovil>(`/firma-movil/${encodeURIComponent(token)}`);
  }

  /** Dirección del borrador para abrirlo en el visor de PDF del celular. */
  urlBorrador(token: string): string {
    return `${PREFIJO_API}/firma-movil/${encodeURIComponent(token)}/pdf`;
  }

  enviarRubrica(token: string, rubricaPng: string): Observable<{ estado: string }> {
    return this.api.enviar(`/firma-movil/${encodeURIComponent(token)}/firmar`, {
      rubrica_png: rubricaPng,
    });
  }
}
