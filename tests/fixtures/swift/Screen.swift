import SwiftUI
import Observation

@Observable
final class Document {
    func refresh() async throws {}
}

struct Screen: View {
    @State private var document = Document()
    var body: some View {
        Text("ready").task { try? await document.refresh() }
    }
}
