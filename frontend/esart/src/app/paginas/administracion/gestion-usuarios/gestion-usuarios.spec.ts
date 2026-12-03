import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { UsuarioGestion } from '../../../nucleo/modelos/administracion';
import { SesionService } from '../../../nucleo/servicios/sesion.service';
import { GestionUsuarios } from './gestion-usuarios';

describe('Gestión de usuarios: cerrar sesiones (S2-04)', () => {
  // Fila de la tabla con valores por defecto; cada prueba cambia lo que necesita.
  const fila = (cambios: Partial<UsuarioGestion>): UsuarioGestion => ({
    id: 7,
    usuario: 'jperez.esart',
    rol: 'USUARIO',
    activo: true,
    bloqueado: false,
    bloqueado_hasta: null,
    intentos_fallidos: 0,
    documento_identidad: '1012345678',
    nombre_completo: 'MY Juan Pérez',
    requiere_cambio_contrasena: false,
    ultimo_acceso_en: null,
    sesiones_abiertas: 0,
    ...cambios,
  });

  /** Crea la página como administrador ('admin.esart') y responde la lista con 'usuarios'. */
  function crear(usuarios: UsuarioGestion[]) {
    const sesionFalsa = {
      puede: () => true,
      usuario: signal({ nombre_usuario: 'admin.esart' }),
    };
    TestBed.configureTestingModule({
      imports: [GestionUsuarios],
      providers: [
        provideRouter([]),
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: SesionService, useValue: sesionFalsa },
      ],
    });
    const fixture = TestBed.createComponent(GestionUsuarios);
    const http = TestBed.inject(HttpTestingController);
    fixture.detectChanges();
    http.expectOne((peticion) => peticion.url === '/api/administracion/usuarios').flush(usuarios);
    fixture.detectChanges();
    const pagina = fixture.nativeElement as HTMLElement;
    const botonCerrar = () =>
      Array.from(pagina.querySelectorAll('button')).find((boton) => boton.textContent?.trim() === 'Cerrar sesiones');
    return { fixture, http, pagina, botonCerrar };
  }

  afterEach(() => {
    TestBed.inject(HttpTestingController).verify();
    vi.restoreAllMocks();
  });

  it('muestra las sesiones abiertas y el botón solo si hay alguna', () => {
    const { pagina, botonCerrar } = crear([fila({ sesiones_abiertas: 2 })]);
    expect(pagina.textContent).toContain('2 sesiones abiertas');
    expect(botonCerrar()).toBeTruthy();
  });

  it('no ofrece cerrar sesiones sin sesiones abiertas ni para el propio usuario', () => {
    const { botonCerrar } = crear([
      fila({ sesiones_abiertas: 0 }),
      fila({ id: 1, usuario: 'admin.esart', sesiones_abiertas: 1 }),
    ]);
    expect(botonCerrar()).toBeUndefined();
  });

  it('confirma, llama al endpoint y actualiza la fila', () => {
    const { fixture, http, pagina, botonCerrar } = crear([fila({ sesiones_abiertas: 1 })]);
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    botonCerrar()!.click();
    const peticion = http.expectOne('/api/administracion/usuarios/7/cerrar-sesiones');
    expect(peticion.request.method).toBe('POST');
    peticion.flush(fila({ sesiones_abiertas: 0 }));
    fixture.detectChanges();
    expect(pagina.textContent).toContain('Se cerraron las sesiones de jperez.esart.');
    expect(pagina.textContent).not.toContain('sesión abierta');
    expect(botonCerrar()).toBeUndefined();
  });

  it('si no se confirma, no llama al endpoint', () => {
    const { http, botonCerrar } = crear([fila({ sesiones_abiertas: 1 })]);
    vi.spyOn(window, 'confirm').mockReturnValue(false);
    botonCerrar()!.click();
    http.expectNone('/api/administracion/usuarios/7/cerrar-sesiones');
  });
});
