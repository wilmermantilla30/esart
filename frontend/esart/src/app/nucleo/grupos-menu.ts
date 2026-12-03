import { ElementoMenu } from './modelos/sesion';

/**
 * Agrupación de la barra superior. La malla de permisos (backend) decide QUÉ módulos ve cada
 * usuario; cómo se agrupan en la barra es decisión visual del front, como los íconos
 * (iconos-menu.ts). Un módulo que no esté en ningún grupo aparece como enlace directo, así
 * agregar módulos nuevos no rompe la barra.
 */
export interface GrupoMenu {
  nombre: string;
  icono: string;
  codigos: readonly string[];
}

export const GRUPOS_MENU: readonly GrupoMenu[] = [
  {
    nombre: 'Notas',
    icono: 'grading',
    codigos: ['NOTAS_CARGA', 'NOTAS_REVISION', 'CONSEJO_ACADEMICO'],
  },
  {
    nombre: 'Administración',
    icono: 'admin_panel_settings',
    codigos: ['INSTRUCTORES', 'USUARIOS', 'PARAMETROS_HABILITACION', 'PERMISOS', 'AUDITORIA'],
  },
];

/**
 * Módulos hijos que el diseño muestra también como enlace propio en la barra, justo después
 * de su módulo padre (por ejemplo "Verificar artillero", dentro de Personal militar).
 */
export const HIJOS_DESTACADOS: readonly string[] = ['PERSONAL_VERIFICAR'];

/** Elemento de la barra: un enlace directo o un grupo con su lista desplegable. */
export type ElementoBarra =
  | { tipo: 'enlace'; modulo: ElementoMenu }
  | { tipo: 'grupo'; nombre: string; icono: string; modulos: ElementoMenu[] };

/**
 * Convierte el menú del backend en los elementos de la barra, conservando su orden:
 * - cada grupo aparece donde está su primer módulo y reúne los demás;
 * - un grupo con un solo módulo permitido se muestra como enlace directo;
 * - los hijos destacados se agregan como enlace después de su padre.
 */
export function elementosDeBarra(menu: readonly ElementoMenu[]): ElementoBarra[] {
  const elementos: ElementoBarra[] = [];
  const gruposArmados = new Map<GrupoMenu, ElementoMenu[]>();

  for (const modulo of menu) {
    const grupo = GRUPOS_MENU.find((candidato) => candidato.codigos.includes(modulo.codigo));
    if (!grupo) {
      elementos.push({ tipo: 'enlace', modulo });
      for (const hijo of modulo.hijos) {
        if (HIJOS_DESTACADOS.includes(hijo.codigo)) elementos.push({ tipo: 'enlace', modulo: hijo });
      }
      continue;
    }
    const modulosDelGrupo = gruposArmados.get(grupo);
    if (modulosDelGrupo) {
      modulosDelGrupo.push(modulo);
    } else {
      const nuevos = [modulo];
      gruposArmados.set(grupo, nuevos);
      elementos.push({ tipo: 'grupo', nombre: grupo.nombre, icono: grupo.icono, modulos: nuevos });
    }
  }

  // Un grupo con un único módulo no necesita lista desplegable.
  return elementos.map((elemento) =>
    elemento.tipo === 'grupo' && elemento.modulos.length === 1
      ? { tipo: 'enlace', modulo: elemento.modulos[0]! }
      : elemento,
  );
}

/**
 * Indica si una ruta de la barra corresponde a la URL actual. Un módulo también queda activo
 * en sus subpáginas, salvo las que tienen su propio enlace en la barra (los hijos destacados).
 */
export function rutaActiva(ruta: string, urlActual: string, rutasConEnlacePropio: readonly string[]): boolean {
  const camino = urlActual.split(/[?#]/)[0]!;
  if (camino === ruta) return true;
  if (!camino.startsWith(ruta + '/')) return false;
  return !rutasConEnlacePropio.some(
    (otra) => otra !== ruta && otra.startsWith(ruta + '/') && (camino === otra || camino.startsWith(otra + '/')),
  );
}
