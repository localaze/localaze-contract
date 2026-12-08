import SwiftUI

struct HomeView: View {
    @EnvironmentObject var translations: Translations

    var body: some View {
        let t = translations.t
        Screen {
            Title(t.homeGreeting(name: "Sam"))
            Banner(t.promoBanner)
            Header(t.menuTitle.uppercased())
            ForEach(menu) { MenuCard(item: $0) }
            ReadyCard(t.orderReady(name: "Sam", drink: "flat white"))
            Muted(t.cartItems(count: 2))
            CheckoutButton(t.checkoutCta)
        }
    }
}

/// The menu is the shop's own data, not a translation.
let menu = [
    MenuItem(name: "Flat white", price: "$4.20"),
    MenuItem(name: "Oat latte", price: "$4.80"),
    MenuItem(name: "Cold brew", price: "$4.50"),
]
