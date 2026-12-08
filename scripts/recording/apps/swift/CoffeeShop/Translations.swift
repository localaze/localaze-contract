import Foundation
import Localaze

/// The app's translations. A newly applied release re-renders every view that
/// reads them.
@MainActor
final class Translations: ObservableObject {
    @Published private(set) var t = Localaze.forLocale(
        matchLocale(Locale.preferredLanguages,
                    supported: Localaze.supportedLocales,
                    fallback: Localaze.sourceLocale),
        config: LocalazeConfig(
            apiKey: "demo-key",
            baseUrl: "http://127.0.0.1:8792",
            applyImmediately: true,
            onDiagnostic: { message, error in print("localaze:", message, error ?? "") },
            transport: LocalazeUrlSessionTransport(),
            storage: LocalazeFileStorage()))

    /// Asks for a newer release every two seconds, for as long as the app runs.
    func watch() async {
        await t.runtime.load()
        print("localaze: on \(t.runtime.version)")
        while !Task.isCancelled {
            if await t.runtime.update().isApplied {
                print("localaze: now on \(t.runtime.version)")
                objectWillChange.send()
            }
            try? await Task.sleep(for: .seconds(2))
        }
    }
}
