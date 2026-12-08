package com.example.coffeeshop

import androidx.compose.runtime.Composable

@Composable
fun HomeScreen(translations: Translations) {
    val t = translations.t
    Screen {
        Title(t.homeGreeting(name = "Sam"))
        Banner(t.promoBanner)
        Header(t.menuTitle.uppercase())
        menu.forEach { MenuCard(it) }
        ReadyCard(t.orderReady(name = "Sam", drink = "flat white"))
        Muted(t.cartItems(count = 2))
        CheckoutButton(t.checkoutCta)
    }
}

/** The menu is the shop's own data, not a translation. */
val menu = listOf(
    MenuItem("Flat white", "$4.20"),
    MenuItem("Oat latte", "$4.80"),
    MenuItem("Cold brew", "$4.50"),
)
