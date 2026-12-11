import { Component, inject } from '@angular/core';

import { ToastService, TipoToast } from './toast.service';

const ICONOS: Record<TipoToast, string> = {
  error: 'error',
  aviso: 'warning',
  exito: 'check_circle',
};
const ESTILOS: Record<TipoToast, string> = {
  error: 'border-error/50 bg-white text-negro-institucional [&_.icono]:text-error',
  aviso: 'border-warning/50 bg-white text-negro-institucional [&_.icono]:text-warning',
  exito: 'border-success/50 bg-white text-negro-institucional [&_.icono]:text-success',
};

/** Contenedor de toasts (uno por aplicación, en app.html). Se anuncian a lectores de pantalla. */
@Component({
  selector: 'esart-toasts',
  template: `
    <div
      class="fixed top-4 right-4 left-4 sm:left-auto z-[100] flex flex-col gap-2 sm:w-96 pointer-events-none"
      aria-live="assertive"
    >
      @for (toast of servicio.toasts(); track toast.id) {
        <div
          role="alert"
          [class]="
            'pointer-events-auto flex items-start gap-3 p-3.5 rounded-xl border shadow-lg ' +
            estilos[toast.tipo]
          "
        >
          <span class="icono material-symbols-outlined" aria-hidden="true">{{
            iconos[toast.tipo]
          }}</span>
          <div class="flex-1 text-sm">
            @if (toast.titulo) {
              <p class="font-headline font-semibold">{{ toast.titulo }}</p>
            }
            <p>{{ toast.mensaje }}</p>
          </div>
          <button
            type="button"
            (click)="servicio.cerrar(toast.id)"
            class="text-azul-pizarra/60 hover:text-azul-pizarra"
            aria-label="Cerrar aviso"
          >
            <span class="material-symbols-outlined text-[18px]" aria-hidden="true">close</span>
          </button>
        </div>
      }
    </div>
  `,
})
export class Toasts {
  protected readonly servicio = inject(ToastService);
  protected readonly iconos = ICONOS;
  protected readonly estilos = ESTILOS;
}
