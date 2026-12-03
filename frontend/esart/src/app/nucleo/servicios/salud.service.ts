import { Injectable, inject } from '@angular/core';
import { Observable, catchError, map, of } from 'rxjs';

import { ClienteApiService } from './cliente-api.service';

/** Ruta pública de salud del backend (rutas/salud.py): 200 si la API y la base de datos responden. */
export const RUTA_SALUD = '/salud';

/** Estado de la conexión con el servidor que se muestra en el indicador del inicio de sesión. */
export type EstadoConexion = 'consultando' | 'conectado' | 'sin-conexion';

/** Respuesta de GET /api/salud (200 con "ok"; 503 con "degradado" si la base de datos no responde). */
interface RespuestaSalud {
  estado: string;
  base_datos: string;
}

/** Consulta si el backend y su base de datos están disponibles. */
@Injectable({ providedIn: 'root' })
export class SaludService {
  private readonly clienteApi = inject(ClienteApiService);

  /**
   * Pregunta una vez por la salud del sistema. Nunca termina en error: un 503 (base de
   * datos caída) o un fallo de red (backend apagado) se informan como 'sin-conexion'.
   */
  consultarConexion(): Observable<EstadoConexion> {
    return this.clienteApi.obtener<RespuestaSalud>(RUTA_SALUD).pipe(
      map((respuesta): EstadoConexion => (respuesta.estado === 'ok' ? 'conectado' : 'sin-conexion')),
      catchError(() => of<EstadoConexion>('sin-conexion')),
    );
  }
}
