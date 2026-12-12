import Foundation
import Security

/// Keychain access group shared by the app and the widget: "TEAMID.no.leafy.app.shared",
/// set as LeafyKeychainGroup in both Info.plists. Keychain sharing needs no App ID registration.
enum LeafyGroup {
    static let keychain = Bundle.main.object(forInfoDictionaryKey: "LeafyKeychainGroup") as? String ?? ""
}

struct KeychainStore: LeafyStore {
    private let service = "no.leafy.app.connection"
    func connection() throws -> Connection? { try read("connection") }
    func save(connection: Connection) throws { try write(connection, account: "connection") }
    func record() throws -> CommandRecord? { try read("latest-command") }
    func save(record: CommandRecord) throws { try write(record, account: "latest-command") }
    /// Non-secret widget snapshot. Readable after first unlock so the widget can draw on a locked phone.
    func snapshot() -> LeafySnapshot? { try? read("snapshot") }
    func save(snapshot: LeafySnapshot) { try? write(snapshot, account: "snapshot", accessible: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly) }
    func forgetConnection() throws {
        let result = SecItemDelete(query("connection") as CFDictionary)
        guard result == errSecSuccess || result == errSecItemNotFound else { throw StorageFailure.status(result) }
        // Retain the latest command: forgetting credentials must not erase an uncertain delivery.
    }
    /// Moves items saved by earlier app versions into the shared group so the widget can read them.
    func shareWithWidget() {
        for account in ["connection", "latest-command"] {
            var shared = query(account)
            guard !LeafyGroup.keychain.isEmpty else { return }
            shared[kSecAttrAccessGroup as String] = LeafyGroup.keychain
            guard SecItemCopyMatching(shared as CFDictionary, nil) == errSecItemNotFound else { continue }
            if account == "connection", let value: Connection = try? read(account) { try? write(value, account: account) }
            if account == "latest-command", let value: CommandRecord = try? read(account) { try? write(value, account: account) }
        }
    }
    /// Without an access group a query matches every group the process may use, including
    /// items saved by earlier app versions in the app's default group.
    private func query(_ account: String) -> [String: Any] {
        [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service,
         kSecAttrAccount as String: account, kSecAttrSynchronizable as String: false]
    }
    private func read<T: Decodable>(_ account: String) throws -> T? {
        var request = query(account)
        request[kSecReturnData as String] = true
        request[kSecMatchLimit as String] = kSecMatchLimitOne
        var item: CFTypeRef?
        let result = SecItemCopyMatching(request as CFDictionary, &item)
        if result == errSecItemNotFound { return nil }
        guard result == errSecSuccess, let data = item as? Data else { throw StorageFailure.status(result) }
        return try JSONDecoder().decode(T.self, from: data)
    }
    /// Writes into the shared group so the widget can read it. Falls back to the app's own
    /// group when the build has no keychain-sharing entitlement (for example an unsigned build).
    private func write<T: Encodable>(_ value: T, account: String,
                                     accessible: CFString = kSecAttrAccessibleWhenUnlockedThisDeviceOnly) throws {
        let data = try JSONEncoder().encode(value)
        let deleted = SecItemDelete(query(account) as CFDictionary)
        guard deleted == errSecSuccess || deleted == errSecItemNotFound else { throw StorageFailure.status(deleted) }
        var item = query(account)
        item[kSecValueData as String] = data
        item[kSecAttrAccessible as String] = accessible
        var added = errSecMissingEntitlement
        if !LeafyGroup.keychain.isEmpty {
            var shared = item
            shared[kSecAttrAccessGroup as String] = LeafyGroup.keychain
            added = SecItemAdd(shared as CFDictionary, nil)
        }
        if added == errSecMissingEntitlement { added = SecItemAdd(item as CFDictionary, nil) }
        guard added == errSecSuccess else { throw StorageFailure.status(added) }
    }
    private enum StorageFailure: Error { case status(OSStatus) }
}
