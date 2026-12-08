import SwiftUI

@main
struct CoffeeShopApp: App {
    @StateObject private var translations = Translations()

    var body: some Scene {
        WindowGroup {
            HomeView()
                .environmentObject(translations)
                .task { await translations.watch() }
        }
    }
}
