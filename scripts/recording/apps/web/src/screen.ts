import type { Localaze } from './localaze.g';

export function draw(t: Localaze): void {
  text('greeting', t.homeGreeting({ name: 'Sam' }));
  text('promo', t.promoBanner);
  text('menu', t.menuTitle);
  text('ready', t.orderReady({ name: 'Sam', drink: 'flat white' }));
  text('bag', t.cartItems({ count: 2 }));
  text('checkout', t.checkoutCta);
}

function text(id: string, value: string): void {
  document.getElementById(id)!.textContent = value;
}
