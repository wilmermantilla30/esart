import { Injectable, signal } from '@angular/core';

/** Tema visual de la aplicación. */
export type Tema = 'claro' | 'oscuro';

/**
 * Clave de localStorage con el tema elegido. Es solo una preferencia visual de este navegador:
 * no guarda nada de la sesión (la sesión vive en la cookie httpOnly).
 */
export const CLAVE_TEMA = 'esart-tema';

/** Tema guardado; si no hay uno válido, el del sistema operativo. */
export function temaInicial(): Tema {
  try {
    const guardado = localStorage.getItem(CLAVE_TEMA);
    if (guardado === 'claro' || guardado === 'oscuro') return guardado;
  } catch {
    // Almacenamiento bloqueado por el navegador: se sigue con el tema del sistema.
  }
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'oscuro' : 'claro';
}

/** Pone o quita la clase "dark" en <html>; styles.css define los colores de cada tema. */
export function aplicarTema(tema: Tema): void {
  document.documentElement.classList.toggle('dark', tema === 'oscuro');
}

/** Tema actual y el cambio entre claro y oscuro (botón sol/luna de la barra superior). */
@Injectable({ providedIn: 'root' })
export class TemaService {
  readonly tema = signal<Tema>(temaInicial());

  /** Cambia al otro tema, lo aplica y lo recuerda en este navegador. */
  alternar(): void {
    const nuevo: Tema = this.tema() === 'oscuro' ? 'claro' : 'oscuro';
    this.tema.set(nuevo);
    aplicarTema(nuevo);
    try {
      localStorage.setItem(CLAVE_TEMA, nuevo);
    } catch {
      // Sin almacenamiento el cambio vale hasta recargar la página.
    }
  }
}
