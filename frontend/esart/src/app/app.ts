import { Component, signal } from '@angular/core';
import { RouterOutlet } from '@angular/router';

import { AvisoInactividad } from './compartido/aviso-inactividad/aviso-inactividad';
import { Toasts } from './compartido/toast/toasts';

@Component({
  imports: [RouterOutlet, AvisoInactividad, Toasts],
  selector: 'app-root',
  styleUrl: './app.css',
  templateUrl: './app.html',
})
export class App {
  protected readonly title = signal('esart');
}
