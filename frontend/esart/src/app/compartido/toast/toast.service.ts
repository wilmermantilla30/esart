import { Injectable, signal } from '@angular/core';

export type TipoToast = 'error' | 'aviso' | 'exito';

export interface Toast {
  id: number;
  tipo: TipoToast;
  titulo: string;
  mensaje: string;
}

/** Tiempo que un toast permanece visible si no se cierra antes. */
export const DURACION_TOAST_MS = 6000;

/**
 * Avisos flotantes (toasts) de toda la aplicación. Cualquier pantalla llama a mostrar(); el
 * contenedor <esart-toasts> (en app.html) los dibuja en la esquina superior derecha.
 */
@Injectable({ providedIn: 'root' })
export class ToastService {
  private siguienteId = 1;
  private readonly lista = signal<Toast[]>([]);
  readonly toasts = this.lista.asReadonly();

  mostrar(
    mensaje: string,
    tipo: TipoToast = 'error',
    titulo = '',
    duracionMs = DURACION_TOAST_MS,
  ): number {
    const id = this.siguienteId++;
    // Un mensaje igual al último no se apila: se reemplaza (p. ej. varios intentos seguidos).
    this.lista.update((actuales) => [
      ...actuales.filter((t) => t.mensaje !== mensaje),
      { id, tipo, titulo, mensaje },
    ]);
    setTimeout(() => this.cerrar(id), duracionMs);
    return id;
  }

  cerrar(id: number): void {
    this.lista.update((actuales) => actuales.filter((t) => t.id !== id));
  }
}
