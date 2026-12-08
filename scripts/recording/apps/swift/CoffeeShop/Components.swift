import SwiftUI

// How the screen looks. No text is chosen here: HomeView passes it in.

extension Color {
    init(hex: UInt32) {
        self.init(red: Double(hex >> 16 & 0xFF) / 255,
                  green: Double(hex >> 8 & 0xFF) / 255,
                  blue: Double(hex & 0xFF) / 255)
    }

    static let paper = Color(hex: 0xFAF7F2)
    static let ink = Color(hex: 0x1C1917)
    static let muted = Color(hex: 0x78716C)
    static let forest = Color(hex: 0x2F5D46)
    static let clay = Color(hex: 0xC8642B)
    static let ready = Color(hex: 0xF3E6D8)
}

struct Screen<Content: View>: View {
    @ViewBuilder let content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: 18) { content }
            .padding(.horizontal, 20)
            .padding(.top, 20)
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            .foregroundStyle(Color.ink)
            .background(Color.paper)
    }
}

struct Title: View {
    let text: String
    init(_ text: String) { self.text = text }

    var body: some View {
        Text(text).font(.system(size: 28, weight: .bold))
    }
}

struct Banner: View {
    let text: String
    init(_ text: String) { self.text = text }

    var body: some View {
        Text(text)
            .font(.system(size: 20, weight: .semibold))
            .foregroundStyle(.white)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(20)
            .background(Color.forest, in: RoundedRectangle(cornerRadius: 14))
    }
}

struct Header: View {
    let text: String
    init(_ text: String) { self.text = text }

    var body: some View {
        Text(text)
            .font(.system(size: 14, weight: .semibold))
            .kerning(1.2)
            .foregroundStyle(Color.muted)
            .padding(.top, 6)
    }
}

struct MenuItem: Identifiable {
    let name: String
    let price: String
    var id: String { name }
}

struct MenuCard: View {
    let item: MenuItem

    var body: some View {
        HStack {
            Text(item.name)
            Spacer()
            Text(item.price).foregroundStyle(Color.muted)
        }
        .font(.system(size: 20, weight: .medium))
        .padding(20)
        .background(.white, in: RoundedRectangle(cornerRadius: 14))
    }
}

struct ReadyCard: View {
    let text: String
    init(_ text: String) { self.text = text }

    var body: some View {
        Text(text)
            .font(.system(size: 20, weight: .semibold))
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(20)
            .background(Color.ready, in: RoundedRectangle(cornerRadius: 14))
            .overlay(RoundedRectangle(cornerRadius: 14).stroke(Color.clay, lineWidth: 1.5))
            .padding(.top, 6)
    }
}

struct Muted: View {
    let text: String
    init(_ text: String) { self.text = text }

    var body: some View {
        Text(text).font(.system(size: 18)).foregroundStyle(Color.muted)
    }
}

struct CheckoutButton: View {
    let title: String
    init(_ title: String) { self.title = title }

    var body: some View {
        Button {} label: {
            Text(title)
                .font(.system(size: 20, weight: .semibold))
                .foregroundStyle(.white)
                .frame(maxWidth: .infinity)
                .padding(.vertical, 18)
                .background(Color.clay, in: RoundedRectangle(cornerRadius: 14))
        }
        .padding(.top, 6)
    }
}
