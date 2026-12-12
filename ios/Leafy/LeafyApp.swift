import SwiftUI
import Network

@main struct LeafyApp: App {
    @StateObject private var model: LeafyModel
    private let network = NWPathMonitor()

    init() {
        KeychainStore().shareWithWidget()
        let model = LeafyModel(store: KeychainStore(), makeClient: {
            try LeafyClient(baseURL: URL(string: $0.address)!, apiToken: $0.token)
        })
        model.publish = { SnapshotStore.save($0) }
        _model = StateObject(wrappedValue: model)
        // "Not on home Wi-Fi" is a guess: no network, or mobile data without Wi-Fi or cable.
        network.pathUpdateHandler = { path in
            let local = path.status == .satisfied &&
                (path.usesInterfaceType(.wifi) || path.usesInterfaceType(.wiredEthernet) || !path.usesInterfaceType(.cellular))
            Task { @MainActor in model.onWiFi = local }
        }
        network.start(queue: DispatchQueue(label: "no.leafy.network"))
    }

    var body: some Scene { WindowGroup { LeafyView(model: model) } }
}
