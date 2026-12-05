// Optional menu-bar and desktop widget. It only displays what devmon.py reports:
// every number comes from that JSON, and anything absent is shown as unavailable.
import AppKit
import SwiftUI
import UserNotifications

// MARK: - The shared format

struct Snapshot: Decodable {
    let schema: Int
    let kind: String
    let generated_at: Double
    let providers: [Provider]
    let alerts: [Alert]
    let guest: Guest
}

struct Provider: Decodable, Identifiable {
    let id: String
    let limits: Limits
    let tokens_today: Tokens?
    var name: String { id == "claude" ? "Claude" : "Codex" }
}

struct Limits: Decodable {
    let five_hour: Limit
    let weekly: Limit
}

struct Limit: Decodable {
    let state: String
    let remaining_percent: Double?
    let resets_at: Double?
    let observed_at: Double?
    let source: String?

    /// The remainder, only while the observed window is still running.
    var remaining: Double? { state == "fresh" || state == "stale" ? remaining_percent : nil }
}

struct Tokens: Decodable {
    let input: Int
    let output: Int
    let cache_read: Int
    let cache_write: Int
    let sources: [String]
}

struct Alert: Decodable {
    let provider: String
    let window: String
    let threshold: Int
    let remaining_percent: Double
    let resets_at: Double
}

struct Guest: Decodable {
    let status: String
    let vm: Machine?
    let workspaces: Workspaces?
    let last_report_at: Double?
}

struct Machine: Decodable {
    let cpu_percent: Double?
    let memory_used: Double?
    let memory_total: Double?
    let disk_used: Double?
    let disk_total: Double?
}

struct Workspaces: Decodable {
    let tasks: Int?
    let active: Int?
}

// MARK: - Text

func age(_ timestamp: Double?, now: Date) -> String {
    guard let timestamp else { return "never" }
    let seconds = max(0, Int(now.timeIntervalSince1970 - timestamp))
    if seconds < 90 { return "\(seconds)s ago" }
    if seconds < 5400 { return "\(seconds / 60)m ago" }
    if seconds < 172_800 { return "\(seconds / 3600)h ago" }
    return "\(seconds / 86400)d ago"
}

func clock(_ timestamp: Double) -> String {
    let formatter = DateFormatter()
    formatter.setLocalizedDateFormatFromTemplate("EEE j:mm")
    return formatter.string(from: Date(timeIntervalSince1970: timestamp))
}

func compact(_ value: Int) -> String {
    for (unit, scale) in [("B", 1e9), ("M", 1e6), ("k", 1e3)] where Double(value) >= scale {
        return String(format: "%.1f%@", Double(value) / scale, unit)
    }
    return String(value)
}

func gigabytes(_ value: Double?) -> String {
    guard let value else { return "–" }
    return String(format: "%.1f GB", value / 1_073_741_824)
}

func describe(_ label: String, _ limit: Limit, now: Date) -> String {
    switch limit.state {
    case "fresh", "stale":
        guard let left = limit.remaining_percent, let reset = limit.resets_at else { return "\(label) unavailable" }
        let stale = limit.state == "stale" ? " · stale" : ""
        let origin = limit.source == "vm" ? "VM" : "Mac"
        return "\(label) \(Int(left.rounded(.down)))% left · resets \(clock(reset))\n"
            + "    seen \(age(limit.observed_at, now: now)) on \(origin)\(stale)"
    case "expired":
        return "\(label) unknown · reset since seen \(age(limit.observed_at, now: now))"
    default:
        return "\(label) unavailable"
    }
}

func tokenText(_ provider: Provider, guest: Guest) -> String {
    let missing = guest.status != "ok" && guest.status != "not_configured"
    guard let tokens = provider.tokens_today else {
        return missing ? "No tokens observed today (VM not read)" : "No tokens observed today"
    }
    let note = missing && !tokens.sources.contains("vm") ? " (VM not included)" : ""
    return "Today: \(compact(tokens.input)) in · \(compact(tokens.output)) out · "
        + "\(compact(tokens.cache_read + tokens.cache_write)) cache\(note)"
}

func guestText(_ guest: Guest, now: Date) -> String {
    switch guest.status {
    case "ok":
        let cpu = guest.vm?.cpu_percent.map { "\(Int($0.rounded()))%" } ?? "–"
        let active = guest.workspaces?.active.map(String.init) ?? "–"
        return "Linux VM · CPU \(cpu) · memory \(gigabytes(guest.vm?.memory_used)) of \(gigabytes(guest.vm?.memory_total))\n"
            + "disk \(gigabytes(guest.vm?.disk_used)) of \(gigabytes(guest.vm?.disk_total)) · \(active) active workspaces"
    case "not_configured":
        return "Linux VM not configured"
    default:
        let reason = ["not_created": "not created", "stopped": "stopped",
                      "needs_provisioning": "needs devup"][guest.status] ?? "unavailable"
        let last = guest.last_report_at.map { " · last read \(age($0, now: now))" } ?? ""
        return "Linux VM \(reason)\(last)"
    }
}

// MARK: - Refreshing

final class Model: ObservableObject {
    @Published var snapshot: Snapshot?
    @Published var failure: String?
    @Published var refreshing = false
    var changed: () -> Void = {}

    func refresh() {
        if refreshing { return }
        refreshing = true
        DispatchQueue.global(qos: .utility).async {
            let result = Result { try Self.query() }
            DispatchQueue.main.async {
                self.refreshing = false
                switch result {
                case .success(let value):
                    self.snapshot = value
                    self.failure = nil
                    value.alerts.forEach(Self.notify)
                case .failure(let error):
                    // The previous snapshot stays, with its own timestamps.
                    self.failure = error.localizedDescription
                }
                self.changed()
            }
        }
    }

    static func query() throws -> Snapshot {
        guard let script = Bundle.main.url(forResource: "devmon", withExtension: "py") else {
            throw CocoaError(.fileNoSuchFile)
        }
        let support = try FileManager.default.url(for: .applicationSupportDirectory, in: .userDomainMask,
                                                  appropriateFor: nil, create: true)
        var arguments = ["-I", script.path, "snapshot", "--state",
                         support.appendingPathComponent("DevMonitor/state.json").path]
        if let file = Bundle.main.url(forResource: "devctl-path", withExtension: "txt") {
            let path = try String(contentsOf: file, encoding: .utf8).trimmingCharacters(in: .newlines)
            if !path.isEmpty { arguments += ["--devctl", path] }
        }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        process.arguments = arguments
        let output = Pipe()
        process.standardOutput = output
        process.standardError = FileHandle.nullDevice
        process.standardInput = FileHandle.nullDevice
        try process.run()
        let watchdog = DispatchWorkItem { process.terminate() }
        DispatchQueue.global().asyncAfter(deadline: .now() + 90, execute: watchdog)
        let data = output.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        watchdog.cancel()
        guard process.terminationStatus == 0 else { throw CocoaError(.executableLoad) }
        return try decode(data)
    }

    static func decode(_ data: Data) throws -> Snapshot {
        let value = try JSONDecoder().decode(Snapshot.self, from: data)
        guard value.schema == 1, value.kind == "host" else { throw CocoaError(.coderReadCorrupt) }
        return value
    }

    static func notify(_ alert: Alert) {
        let content = UNMutableNotificationContent()
        let provider = alert.provider == "claude" ? "Claude" : "Codex"
        let window = alert.window == "five_hour" ? "five-hour" : "weekly"
        content.title = "\(provider): \(window) limit below \(alert.threshold)%"
        content.body = "\(Int(alert.remaining_percent.rounded(.down)))% left · resets \(clock(alert.resets_at))"
        content.sound = .default
        let identifier = "\(alert.provider)-\(alert.window)-\(alert.threshold)-\(Int(alert.resets_at))"
        UNUserNotificationCenter.current().add(
            UNNotificationRequest(identifier: identifier, content: content, trigger: nil))
    }
}

// MARK: - Widget

struct Ring: View {
    let limit: Limit
    let color: Color
    let diameter: CGFloat

    var body: some View {
        ZStack {
            if let remaining = limit.remaining {
                Circle().stroke(color.opacity(0.18), lineWidth: 7)
                Circle().trim(from: 0, to: min(1, remaining / 100))
                    .stroke(color.opacity(limit.state == "stale" ? 0.4 : 1),
                            style: StrokeStyle(lineWidth: 7, lineCap: .round))
                    .rotationEffect(.degrees(-90))
            } else {
                // Dashed: no current value, which is different from nothing left.
                Circle().stroke(Color.secondary.opacity(0.35), style: StrokeStyle(lineWidth: 3, dash: [3, 5]))
            }
        }
        .frame(width: diameter, height: diameter)
    }
}

struct ProviderRow: View {
    let provider: Provider
    let guest: Guest
    let now: Date

    var color: Color { provider.id == "claude" ? .orange : .blue }

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            ZStack {
                Ring(limit: provider.limits.five_hour, color: color, diameter: 62)
                Ring(limit: provider.limits.weekly, color: color, diameter: 42)
            }
            .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 3) {
                Text(provider.name).font(.headline).foregroundColor(color)
                Text(describe("5h", provider.limits.five_hour, now: now))
                Text(describe("Week", provider.limits.weekly, now: now))
                Text(tokenText(provider, guest: guest)).foregroundColor(.secondary)
            }
            .font(.caption)
            .fixedSize(horizontal: false, vertical: true)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

struct Widget: View {
    @ObservedObject var model: Model

    var body: some View {
        TimelineView(.periodic(from: .now, by: 30)) { context in
            VStack(alignment: .leading, spacing: 12) {
                if let snapshot = model.snapshot {
                    if snapshot.providers.isEmpty {
                        Text("No local Claude or Codex activity found").font(.caption)
                    }
                    ForEach(snapshot.providers) { ProviderRow(provider: $0, guest: snapshot.guest, now: context.date) }
                    Divider()
                    Text(guestText(snapshot.guest, now: context.date)).font(.caption)
                    Text("Screen refreshed \(age(snapshot.generated_at, now: context.date))")
                        .font(.caption2).foregroundColor(.secondary)
                } else {
                    Text(model.failure == nil ? "Reading…" : "No data").font(.caption)
                }
                if model.failure != nil {
                    Text("Last refresh failed").font(.caption2).foregroundColor(.red)
                }
            }
            .padding(14)
            .frame(width: 320, alignment: .leading)
            .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
        }
    }
}

// MARK: - Application

final class Delegate: NSObject, NSApplicationDelegate, NSMenuDelegate, UNUserNotificationCenterDelegate {
    let model = Model()
    var item: NSStatusItem!
    var panel: NSPanel!
    var hosting: NSHostingView<Widget>!
    var timer: Timer?
    let defaults = UserDefaults.standard

    var visible: Bool {
        get { defaults.object(forKey: "visible") as? Bool ?? true }
        set { defaults.set(newValue, forKey: "visible") }
    }
    var onTop: Bool {
        get { defaults.bool(forKey: "onTop") }
        set { defaults.set(newValue, forKey: "onTop") }
    }
    /// How often this Mac re-reads local files and the VM. It does not make provider data newer.
    var interval: Double { max(15, defaults.object(forKey: "refreshSeconds") as? Double ?? 60) }

    func applicationDidFinishLaunching(_ notification: Notification) {
        item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        item.button?.title = "◔"
        let menu = NSMenu()
        menu.delegate = self
        item.menu = menu

        hosting = NSHostingView(rootView: Widget(model: model))
        panel = NSPanel(contentRect: NSRect(x: 0, y: 0, width: 320, height: 120),
                        styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.hidesOnDeactivate = false
        panel.isMovableByWindowBackground = true
        panel.collectionBehavior = [.canJoinAllSpaces, .stationary]
        panel.contentView = hosting
        if !panel.setFrameUsingName("widget"), let screen = NSScreen.main?.visibleFrame {
            panel.setFrameTopLeftPoint(NSPoint(x: screen.maxX - 340, y: screen.maxY - 20))
        }
        panel.setFrameAutosaveName("widget")
        apply()

        model.changed = { [weak self] in self?.updated() }
        UNUserNotificationCenter.current().delegate = self
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { _, _ in
            DispatchQueue.main.async { self.model.refresh() }
        }
        timer = Timer.scheduledTimer(withTimeInterval: interval, repeats: true) { [weak self] _ in
            self?.model.refresh()
        }
        timer?.tolerance = interval / 5
        NSWorkspace.shared.notificationCenter.addObserver(
            self, selector: #selector(refresh), name: NSWorkspace.didWakeNotification, object: nil)
    }

    func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification,
                                withCompletionHandler handler: @escaping (UNNotificationPresentationOptions) -> Void) {
        handler([.banner, .sound])
    }

    func apply() {
        panel.level = onTop ? .floating : .normal
        if visible { panel.orderFrontRegardless() } else { panel.orderOut(nil) }
    }

    func updated() {
        // Menu bar: the lowest current remainder per provider, or a dash.
        let parts = (model.snapshot?.providers ?? []).map { provider -> String in
            let values = [provider.limits.five_hour.remaining, provider.limits.weekly.remaining].compactMap { $0 }
            let text = values.min().map { "\(Int($0.rounded(.down)))%" } ?? "–"
            return "\(provider.name) \(text)"
        }
        item.button?.title = (model.failure == nil ? "" : "! ") + (parts.isEmpty ? "◔" : parts.joined(separator: "  "))
        // Grow downwards so the widget stays where it was placed.
        DispatchQueue.main.async {
            let top = NSPoint(x: self.panel.frame.minX, y: self.panel.frame.maxY)
            self.panel.setContentSize(self.hosting.fittingSize)
            self.panel.setFrameTopLeftPoint(top)
        }
    }

    func menuNeedsUpdate(_ menu: NSMenu) {
        menu.removeAllItems()
        let now = Date()
        func information(_ text: String) {
            for line in text.split(separator: "\n") {
                let entry = NSMenuItem(title: String(line), action: nil, keyEquivalent: "")
                entry.isEnabled = false
                menu.addItem(entry)
            }
        }
        if let snapshot = model.snapshot {
            for provider in snapshot.providers {
                information([provider.name, describe("5h", provider.limits.five_hour, now: now),
                             describe("Week", provider.limits.weekly, now: now),
                             tokenText(provider, guest: snapshot.guest)].joined(separator: "\n"))
                menu.addItem(.separator())
            }
            information(guestText(snapshot.guest, now: now))
            information("Screen refreshed \(age(snapshot.generated_at, now: now))")
        }
        if let failure = model.failure { information("Refresh failed: \(failure)") }
        menu.addItem(.separator())
        func command(_ title: String, _ action: Selector, key: String = "", checked: Bool = false) {
            let entry = NSMenuItem(title: title, action: action, keyEquivalent: key)
            entry.target = self
            entry.state = checked ? .on : .off
            menu.addItem(entry)
        }
        command("Refresh Now", #selector(refresh), key: "r")
        command(visible ? "Hide Widget" : "Show Widget", #selector(toggleVisible))
        command("Keep Widget on Top", #selector(toggleTop), checked: onTop)
        command("Quit", #selector(quit), key: "q")
    }

    @objc func refresh() { model.refresh() }
    @objc func toggleVisible() { visible.toggle(); apply() }
    @objc func toggleTop() { onTop.toggle(); apply() }
    @objc func quit() { NSApp.terminate(nil) }
}

@main
enum DevMonitor {
    static func main() {
        // Build check: decode a real snapshot from standard input without opening a window.
        if CommandLine.arguments.contains("--check") {
            do {
                let value = try Model.decode(FileHandle.standardInput.readDataToEndOfFile())
                print("ok: \(value.providers.count) providers, guest \(value.guest.status)")
                exit(0)
            } catch {
                print("invalid snapshot: \(error)")
                exit(1)
            }
        }
        let application = NSApplication.shared
        let delegate = Delegate()
        application.delegate = delegate
        application.setActivationPolicy(.accessory)
        withExtendedLifetime(delegate) { application.run() }
    }
}
