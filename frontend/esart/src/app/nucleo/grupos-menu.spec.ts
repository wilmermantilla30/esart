import { ElementoMenu } from './modelos/sesion';
import { elementosDeBarra, rutaActiva } from './grupos-menu';

/** Módulo del menú con lo mínimo para estas pruebas. */
function modulo(codigo: string, ruta: string, hijos: ElementoMenu[] = []): ElementoMenu {
  return { codigo, nombre: codigo, ruta, operaciones: ['leer'], hijos };
}

describe('Agrupación de la barra superior', () => {
  it('agrupa por el primer módulo del grupo y conserva el orden del menú', () => {
    const elementos = elementosDeBarra([
      modulo('DASHBOARD', '/dashboard'),
      modulo('NOTAS_CARGA', '/notas/mis-materias'),
      modulo('CURSOS', '/cursos'),
      modulo('CONSEJO_ACADEMICO', '/notas/consejo'),
    ]);
    expect(elementos.map((e) => (e.tipo === 'enlace' ? e.modulo.codigo : e.nombre))).toEqual([
      'DASHBOARD',
      'Notas',
      'CURSOS',
    ]);
    const notas = elementos[1]!;
    expect(notas.tipo === 'grupo' && notas.modulos.map((m) => m.codigo)).toEqual([
      'NOTAS_CARGA',
      'CONSEJO_ACADEMICO',
    ]);
  });

  it('un grupo con un solo módulo permitido queda como enlace directo', () => {
    const elementos = elementosDeBarra([modulo('AUDITORIA', '/administracion/auditoria')]);
    expect(elementos).toEqual([{ tipo: 'enlace', modulo: modulo('AUDITORIA', '/administracion/auditoria') }]);
  });

  it('un módulo nuevo sin grupo aparece como enlace y no rompe la barra', () => {
    const elementos = elementosDeBarra([modulo('MODULO_NUEVO', '/nuevo')]);
    expect(elementos[0]!.tipo).toBe('enlace');
  });

  it('agrega "Verificar artillero" después de Personal militar', () => {
    const elementos = elementosDeBarra([
      modulo('PERSONAL_MILITAR', '/personal', [
        modulo('PERSONAL_VERIFICAR', '/personal/verificar'),
        modulo('PERSONAL_HABILITADOS', '/personal/habilitados'),
      ]),
    ]);
    expect(elementos.map((e) => e.tipo === 'enlace' && e.modulo.codigo)).toEqual([
      'PERSONAL_MILITAR',
      'PERSONAL_VERIFICAR',
    ]);
  });

  it('marca activo el enlace más preciso de la barra', () => {
    const rutas = ['/personal', '/personal/verificar', '/cursos'];
    expect(rutaActiva('/personal', '/personal/habilitados', rutas)).toBe(true);
    expect(rutaActiva('/personal', '/personal/verificar?documento=1', rutas)).toBe(false);
    expect(rutaActiva('/personal/verificar', '/personal/verificar?documento=1', rutas)).toBe(true);
    expect(rutaActiva('/cursos', '/cursos/12', rutas)).toBe(true);
    expect(rutaActiva('/cursos', '/cursos-viejos', rutas)).toBe(false);
  });
});
