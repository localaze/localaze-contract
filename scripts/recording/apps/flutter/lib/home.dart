import 'package:flutter/material.dart';
import 'package:localaze_flutter/localaze_flutter.dart';

import 'localaze.g.dart';
import 'widgets.dart';

class Home extends StatelessWidget {
  const Home({super.key});

  @override
  Widget build(BuildContext context) {
    final t = LocalazeScope.of<Localaze>(context);
    return Screen([
      Greeting(t.homeGreeting(name: 'Sam')),
      Promo(t.promoBanner),
      SectionHeader(t.menuTitle.toUpperCase()),
      for (final item in menu) MenuCard(item),
      ReadyCard(t.orderReady(name: 'Sam', drink: 'flat white')),
      Muted(t.cartItems(count: 2)),
      CheckoutButton(t.checkoutCta),
    ]);
  }
}

/// The menu is the shop's own data, not a translation.
const menu = [
  MenuItem('Flat white', r'$4.20'),
  MenuItem('Oat latte', r'$4.80'),
  MenuItem('Cold brew', r'$4.50'),
];
