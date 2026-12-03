import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { ElementoMenu } from '../../nucleo/modelos/sesion';
import { SesionService } from '../../nucleo/servicios/sesion.service';
import { Plataforma } from './plataforma';

const MENU_USUARIO: ElementoMenu[] = [
  { codigo: 'DASHBOARD', nombre: 'Panel principal', ruta: '/dashboard', operaciones: ['leer'], hijos: [] },
  {
    codigo: 'PERSONAL_MILITAR',
    nombre: 'Personal militar',
    ruta: '/personal',
    operaciones: ['leer'],
    hijos: [
      { codigo: 'PERSONAL_VERIFICAR', nombre: 'Verificar artillero', ruta: '/personal/verificar', operaciones: ['leer'], hijos: [] },
    ],
  },
];

describe('Plataforma (barra superior por permisos, HU-09)', () => {
  async function crearConMenu(menu: ElementoMenu[], permisos: string[]) {
    TestBed.configureTestingModule({
      imports: [Plataforma],
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    });
    const sesion = TestBed.inject(SesionService);
    sesion.renovarSesion().subscribe();
    TestBed.inject(HttpTestingController)
      .expectOne('/api/auth/yo')
      .flush({
        nombre_usuario: 'usuario1.esart',
        nombre_completo: 'MY Juan Pérez',
        rol: 'USUARIO',
        permisos,
        menu,
        expira_por_inactividad_segundos: 1800,
      });
    const fixture = TestBed.createComponent(Plataforma);
    TestBed.inject(HttpTestingController)
      .expectOne('/api/salud')
      .flush({ estado: 'ok', base_datos: 'ok' });
    await fixture.whenStable();
    return { pagina: fixture.nativeElement as HTMLElement, sesion, fixture };
  }

  it('dibuja en la barra solo los módulos del menú del usuario', async () => {
    const { pagina } = await crearConMenu(MENU_USUARIO, ['DASHBOARD', 'PERSONAL_MILITAR', 'PERSONAL_VERIFICAR']);
    // El segundo <span> de cada enlace es el nombre (el primero es el ícono).
    const enlaces = [...pagina.querySelectorAll('#navegacion-principal a span:last-child')].map((s) => s.textContent?.trim());
    // "Verificar artillero" es hijo de Personal militar, pero el diseño le da enlace propio.
    expect(enlaces).toEqual(['Panel principal', 'Personal militar', 'Verificar artillero']);
    expect(pagina.textContent).not.toContain('Gestión de usuarios');
  });

  it('muestra el usuario con sus iniciales y, en su menú, el rol y cerrar sesión', async () => {
    const { pagina, fixture } = await crearConMenu(MENU_USUARIO, []);
    expect(pagina.textContent).toContain('MY Juan Pérez');
    expect(pagina.textContent).toContain('MJ');
    expect(pagina.textContent).not.toContain('Cerrar sesión');
    pagina.querySelector<HTMLButtonElement>('button[aria-label^="Menú de usuario"]')!.click();
    await fixture.whenStable();
    expect(pagina.textContent).toContain('usuario1.esart · Usuario');
    expect(pagina.textContent).toContain('Cerrar sesión');
  });

  it('agrupa los módulos de notas en una lista desplegable', async () => {
    const menu: ElementoMenu[] = [
      ...MENU_USUARIO,
      { codigo: 'NOTAS_CARGA', nombre: 'Carga de notas', ruta: '/notas/mis-materias', operaciones: ['leer'], hijos: [] },
      { codigo: 'NOTAS_REVISION', nombre: 'Revisión de notas', ruta: '/notas/revision', operaciones: ['leer'], hijos: [] },
    ];
    const { pagina, fixture } = await crearConMenu(menu, []);
    const boton = [...pagina.querySelectorAll<HTMLButtonElement>('#navegacion-principal button')].find((b) =>
      b.textContent?.includes('Notas'),
    )!;
    expect(boton.getAttribute('aria-expanded')).toBe('false');
    expect(pagina.textContent).not.toContain('Carga de notas');
    boton.click();
    await fixture.whenStable();
    expect(boton.getAttribute('aria-expanded')).toBe('true');
    expect(pagina.textContent).toContain('Carga de notas');
    expect(pagina.textContent).toContain('Revisión de notas');
  });

  it('el indicador CEMIL refleja la salud del sistema', async () => {
    const { pagina } = await crearConMenu(MENU_USUARIO, []);
    expect(pagina.querySelector('header [role="status"]')?.textContent?.trim()).toBe('CEMIL');
  });

  it('avisa si el rol no tiene módulos asignados', async () => {
    const { pagina } = await crearConMenu([], []);
    expect(pagina.textContent).toContain('Su rol no tiene módulos asignados.');
  });

  it('tienePermiso refleja la malla recibida', async () => {
    const { sesion } = await crearConMenu(MENU_USUARIO, ['PERSONAL_VERIFICAR', 'VER_DOCUMENTO_COMPLETO']);
    expect(sesion.tienePermiso('VER_DOCUMENTO_COMPLETO')).toBe(true);
    expect(sesion.tienePermiso('USUARIOS')).toBe(false);
  });
});
