import { Component, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';

import { InsigniaEstado } from '../../../compartido/insignia-estado/insignia-estado';
import { ErrorApi, leerErrorApi } from '../../../nucleo/modelos/error-api';
import { ElementoHabilitacion, FiltroEstado, PaginaHabilitacion } from '../../../nucleo/modelos/verificacion';
import { VerificacionService } from '../../../nucleo/servicios/verificacion.service';
import { PARAMETRO_CEDULA, inicialesDeNombre } from '../verificar-artillero/verificar-artillero';

/** Filas por página del listado (el backend admite hasta 200). */
const TAMANO_PAGINA = 25;

/** Opciones del filtro de estado (el valor es el que entiende el backend). */
const OPCIONES_ESTADO: ReadonlyArray<{ valor: FiltroEstado; texto: string }> = [
  { valor: '', texto: 'Todos' },
  { valor: 'APTO', texto: 'APTO' },
  { valor: 'NO_APTO', texto: 'NO APTO' },
  { valor: 'POR_VENCER', texto: 'Reentrenamiento por vencer' },
];

/**
 * Habilitados (componente PERSONAL_HABILITADOS), diseño maestro-detalle de Stitch: listado de
 * artilleros con su estado y filtros por estado y texto; al lado, la ficha del artillero
 * seleccionado (con los mismos datos del listado) y el acceso a su verificación completa.
 */
@Component({
  selector: 'esart-habilitados',
  imports: [FormsModule, RouterLink, InsigniaEstado],
  templateUrl: './habilitados.html',
})
export class Habilitados {
  private readonly verificacion = inject(VerificacionService);

  protected readonly opcionesEstado = OPCIONES_ESTADO;
  protected readonly parametroCedula = PARAMETRO_CEDULA;

  protected estado: FiltroEstado = '';
  protected texto = '';
  protected readonly pagina = signal(1);

  protected readonly cargando = signal(false);
  protected readonly datos = signal<PaginaHabilitacion | null>(null);
  protected readonly error = signal<ErrorApi | null>(null);

  /** Artillero cuya ficha se muestra al lado del listado. */
  protected readonly seleccionado = signal<ElementoHabilitacion | null>(null);
  protected readonly iniciales = inicialesDeNombre;

  /** "1–25 de 130": filas que se ven de la página actual. */
  protected readonly rangoVisible = computed(() => {
    const pagina = this.datos();
    if (!pagina || pagina.total_elementos === 0) return '0 de 0';
    const desde = (pagina.pagina - 1) * pagina.tamano_pagina + 1;
    const hasta = desde + pagina.elementos.length - 1;
    return `${desde}–${hasta} de ${pagina.total_elementos}`;
  });

  constructor() {
    this.verificacion.personalActualizado$
      .pipe(takeUntilDestroyed())
      .subscribe(() => this.cargar());
    // Se puede llegar con el filtro ya puesto, por ejemplo desde el panel (?estado=POR_VENCER).
    const estadoInicial = inject(ActivatedRoute).snapshot.queryParamMap.get(
      'estado',
    ) as FiltroEstado | null;
    if (estadoInicial && OPCIONES_ESTADO.some((opcion) => opcion.valor === estadoInicial)) {
      this.estado = estadoInicial;
    }
    this.cargar();
  }

  /** Aplica los filtros desde la primera página. */
  protected buscar(): void {
    this.pagina.set(1);
    this.cargar();
  }

  protected limpiarFiltros(): void {
    this.estado = '';
    this.texto = '';
    this.buscar();
  }

  protected seleccionar(fila: ElementoHabilitacion): void {
    this.seleccionado.set(fila);
  }

  protected irAPagina(pagina: number): void {
    this.pagina.set(pagina);
    this.cargar();
  }

  private cargar(): void {
    this.cargando.set(true);
    this.error.set(null);
    this.verificacion
      .listarHabilitacion({
        estado: this.estado,
        texto: this.texto,
        pagina: this.pagina(),
        tamano_pagina: TAMANO_PAGINA,
      })
      .subscribe({
        next: (respuesta) => {
          this.datos.set(respuesta);
          // Se conserva la ficha abierta si el artillero sigue en la página; si no, la del primero.
          const actual = this.seleccionado()?.numero_documento;
          this.seleccionado.set(
            respuesta.elementos.find((fila) => fila.numero_documento === actual) ??
              respuesta.elementos[0] ??
              null,
          );
          this.cargando.set(false);
        },
        error: (error: unknown) => {
          this.error.set(leerErrorApi(error));
          this.cargando.set(false);
        },
      });
  }

  /** Fecha AAAA-MM-DD en formato legible, sin desfase por zona horaria. */
  protected fecha(valor: string | null): string {
    if (!valor) {
      return '—';
    }
    const [anio, mes, dia] = valor.split('-').map(Number);
    return new Date(anio!, mes! - 1, dia!).toLocaleDateString('es-CO', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
    });
  }
}
