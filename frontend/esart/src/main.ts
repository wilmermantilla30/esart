import { bootstrapApplication } from '@angular/platform-browser';
import { appConfig } from './app/app.config';
import { App } from './app/app';
import { aplicarTema, temaInicial } from './app/nucleo/servicios/tema.service';

// El tema se aplica antes de arrancar Angular para que la página no se vea clara un instante.
aplicarTema(temaInicial());

bootstrapApplication(App, appConfig)
  .catch((err) => console.error(err));
