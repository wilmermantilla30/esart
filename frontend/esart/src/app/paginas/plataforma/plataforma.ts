import { Component, ElementRef, HostListener, computed, inject, signal } from '@angular/core';
import { NavigationEnd, Router, RouterLink, RouterOutlet } from '@angular/router';
import { filter, map } from 'rxjs';
import { takeUntilDestroyed, toSignal } from '@angular/core/rxjs-interop';

import { PieInstitucional } from '../../compartido/pie-institucional/pie-institucional';
import { MenuSeguridad } from '../../compartido/menu-seguridad/menu-seguridad';
import { ElementoBarra, elementosDeBarra, rutaActiva } from '../../nucleo/grupos-menu';
import { iconoDeComponente } from '../../nucleo/iconos-menu';
import { ElementoMenu } from '../../nucleo/modelos/sesion';
import { RUTA_PAGINA_INICIO_SESION } from '../../nucleo/rutas-paginas';
import { EstadoConexion, SaludService } from '../../nucleo/servicios/salud.service';
import { SesionService } from '../../nucleo/servicios/sesion.service';
import { TemaService } from '../../nucleo/servicios/tema.service';

/** Nombre visible de cada código de rol (la base solo admite ADMINISTRADOR y USUARIO). */
const NOMBRES_DE_ROL: Readonly<Record<string, string>> = {
  ADMINISTRADOR: 'Administrador',
  USUARIO: 'Usuario',
};

/** Texto y colores del indicador CEMIL según la salud del sistema (GET /api/salud). */
const INDICADOR_CONEXION: Readonly<Record<EstadoConexion, { texto: string; clases: string }>> = {
  consultando: { texto: 'CEMIL…', clases: 'bg-barra-activa text-sobre-barra-suave' },
  conectado: { texto: 'CEMIL', clases: 'bg-noche-exito-fondo text-noche-exito' },
  'sin-conexion': { texto: 'CEMIL sin conexión', clases: 'bg-noche-error-fondo text-noche-error' },
};

/**
 * Marco de todas las páginas internas (diseño "Panel principal" de Stitch): barra superior con
 * los módulos que la malla de permisos le concede al usuario (menú de /api/auth/yo), agrupados
 * en listas desplegables; indicador de conexión, cambio de tema, seguridad de la cuenta y menú
 * del usuario. Debajo va el contenido de la página activa.
 */
@Component({
  selector: 'esart-plataforma',
  imports: [RouterOutlet, RouterLink, PieInstitucional, MenuSeguridad],
  templateUrl: './plataforma.html',
})
export class Plataforma {
  private readonly sesion = inject(SesionService);
  private readonly enrutador = inject(Router);
  private readonly elemento = inject(ElementRef<HTMLElement>);
  protected readonly temas = inject(TemaService);

  protected readonly usuario = this.sesion.usuario;
  protected readonly iconoDeComponente = iconoDeComponente;

  /** Elementos de la barra: enlaces directos y grupos desplegables, en el orden del menú. */
  protected readonly elementos = computed<ElementoBarra[]>(() =>
    elementosDeBarra(this.sesion.menu() ?? []),
  );

  /** Rutas que tienen enlace propio en la barra (para marcar activo solo el más preciso). */
  private readonly rutasDeLaBarra = computed(() =>
    this.elementos().flatMap((elemento) =>
      elemento.tipo === 'enlace' ? [elemento.modulo.ruta] : elemento.modulos.map((m) => m.ruta),
    ),
  );

  /** URL actual, para marcar el enlace activo. */
  private readonly urlActual = toSignal(
    this.enrutador.events.pipe(
      filter((evento) => evento instanceof NavigationEnd),
      map(() => this.enrutador.url),
    ),
    { initialValue: this.enrutador.url },
  );

  /** Grupo cuya lista está abierta ('usuario' es el menú de la cuenta); null si ninguno. */
  protected readonly desplegableAbierto = signal<string | null>(null);
  /** En pantallas pequeñas la barra se reemplaza por un panel que se abre con el botón de menú. */
  protected readonly menuMovilAbierto = signal(false);
  protected readonly cerrandoSesion = signal(false);

  protected readonly estadoConexion = signal<EstadoConexion>('consultando');
  protected readonly indicadorConexion = computed(() => INDICADOR_CONEXION[this.estadoConexion()]);

  /** Iniciales para el avatar: primeras letras de las dos primeras palabras del nombre. */
  protected readonly iniciales = computed(() => {
    const nombre = this.usuario()?.nombre_completo || this.usuario()?.nombre_usuario || '';
    return nombre
      .split(/[\s.]+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((parte) => parte[0]!.toUpperCase())
      .join('');
  });

  protected readonly nombreRol = computed(() => {
    const rol = this.usuario()?.rol ?? '';
    return NOMBRES_DE_ROL[rol] ?? rol;
  });

  constructor() {
    // Al navegar se cierran las listas abiertas y el panel del celular.
    this.enrutador.events
      .pipe(
        filter((evento) => evento instanceof NavigationEnd),
        takeUntilDestroyed(),
      )
      .subscribe(() => this.cerrarTodo());
    inject(SaludService)
      .consultarConexion()
      .pipe(takeUntilDestroyed())
      .subscribe((estado) => this.estadoConexion.set(estado));
  }

  /** true si el módulo corresponde a la página abierta. */
  protected activo(modulo: ElementoMenu): boolean {
    return rutaActiva(modulo.ruta, this.urlActual(), this.rutasDeLaBarra());
  }

  /** true si alguno de los módulos del grupo corresponde a la página abierta. */
  protected grupoActivo(modulos: ElementoMenu[]): boolean {
    return modulos.some((modulo) => this.activo(modulo));
  }

  protected alternarDesplegable(nombre: string): void {
    this.desplegableAbierto.update((abierto) => (abierto === nombre ? null : nombre));
  }

  protected alternarMenuMovil(): void {
    this.menuMovilAbierto.update((abierto) => !abierto);
  }

  protected cerrarTodo(): void {
    this.desplegableAbierto.set(null);
    this.menuMovilAbierto.set(false);
  }

  /** Un clic fuera de la barra cierra la lista que esté abierta. */
  @HostListener('document:click', ['$event'])
  protected clicEnDocumento(evento: MouseEvent): void {
    const barra = (this.elemento.nativeElement as HTMLElement).querySelector('header');
    if (barra && !barra.contains(evento.target as Node)) this.desplegableAbierto.set(null);
  }

  /** Escape cierra las listas y el panel del celular. */
  @HostListener('document:keydown.escape')
  protected teclaEscape(): void {
    this.cerrarTodo();
  }

  protected cerrarSesion(): void {
    if (this.cerrandoSesion()) {
      return;
    }
    this.cerrandoSesion.set(true);
    // cerrarSesion nunca falla: aunque no haya red, el estado local se limpia y se sale.
    this.sesion.cerrarSesion().subscribe({
      complete: () => void this.enrutador.navigate(['/', RUTA_PAGINA_INICIO_SESION]),
    });
  }
}
