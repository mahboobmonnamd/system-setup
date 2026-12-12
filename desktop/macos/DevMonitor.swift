// Optional menu-bar and desktop widget. It only displays what devmon.py reports:
// every number comes from that JSON, and anything absent is shown as unavailable.
import AppKit
import SwiftUI
import UserNotifications

let staleAfter: TimeInterval = 30 * 60  // STALE_AFTER in devmon.py

/// How often this Mac re-reads local files and the VM. It does not make provider data newer.
func refreshInterval() -> TimeInterval {
    let configured = UserDefaults.standard.object(forKey: "refreshSeconds") as? Double ?? 60
    return min(3600, max(15, configured))
}

/// False once refreshing has failed long enough that machine figures no longer describe now.
func isCurrent(_ snapshot: Snapshot, now: Date) -> Bool {
    now.timeIntervalSince1970 - snapshot.generated_at <= max(600, 3 * refreshInterval())
}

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

    /// The state at the moment of drawing: a kept snapshot must age even if refreshing fails.
    func current(_ now: Date) -> String {
        guard state != "unavailable", let observed_at, let resets_at else { return "unavailable" }
        let time = now.timeIntervalSince1970
        if resets_at <= time { return "expired" }
        return time - observed_at > staleAfter ? "stale" : "fresh"
    }

    /// The remainder, only while the observed window is still running.
    func remaining(_ now: Date) -> Double? {
        let state = current(now)
        return state == "fresh" || state == "stale" ? remaining_percent : nil
    }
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
    let workspace_mode: String?
    let vm: Machine?
    let workspaces: Workspaces?
    let active_tasks: [ActiveTask]?
    let last_report_at: Double?
}

struct ActiveTask: Decodable {
    let name: String
    let cpu_percent: Double?
    let memory: Double?
    let memory_limit: Double?
    let duration: Double?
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
    let containers: Int?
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
    let state = limit.current(now)
    switch state {
    case "fresh", "stale":
        guard let left = limit.remaining_percent, let reset = limit.resets_at else { return "\(label) unavailable" }
        let stale = state == "stale" ? " · stale" : ""
        let origin = limit.source == "vm" ? "VM" : "Mac"
        return "\(label) \(Int(left.rounded(.down)))% left · resets \(clock(reset))\n"
            + "    seen \(age(limit.observed_at, now: now)) on \(origin)\(stale)"
    case "expired":
        return "\(label) unknown · reset since seen \(age(limit.observed_at, now: now))"
    default:
        return "\(label) unavailable"
    }
}

func tokenText(_ provider: Provider, snapshot: Snapshot, now: Date) -> String {
    let read = Date(timeIntervalSince1970: snapshot.generated_at)
    guard Calendar.current.isDate(read, inSameDayAs: now) else { return "Tokens today not read yet" }
    let guest = snapshot.guest
    let missing = guest.status != "ok" && guest.status != "not_configured"
    guard let tokens = provider.tokens_today else {
        return missing ? "No tokens observed today (VM not read)" : "No tokens observed today"
    }
    var note = ""
    if missing { note = tokens.sources.contains("vm") ? " (VM as of its last read)" : " (VM not included)" }
    return "Today: \(compact(tokens.input)) in · \(compact(tokens.output)) out · "
        + "\(compact(tokens.cache_read)) cache read · \(compact(tokens.cache_write)) cache write\(note)"
}

func guestText(_ snapshot: Snapshot, now: Date) -> String {
    let guest = snapshot.guest
    if guest.status != "not_configured" && !isCurrent(snapshot, now: now) {
        return "Linux VM · no current reading"
    }
    switch guest.status {
    case "ok":
        let cpu = guest.vm?.cpu_percent.map { "\(Int($0.rounded()))%" } ?? "–"
        let active = guest.workspaces?.active.map(String.init) ?? "–"
        let containers = guest.workspaces?.containers.map(String.init) ?? "–"
        let mode = guest.workspace_mode == "shared" ? " · Mac-shared source" : ""
        return "Linux VM\(mode) · CPU \(cpu) · memory \(gigabytes(guest.vm?.memory_used)) of \(gigabytes(guest.vm?.memory_total))\n"
            + "disk \(gigabytes(guest.vm?.disk_used)) of \(gigabytes(guest.vm?.disk_total))\n"
            + "\(active) active workspaces · \(containers) containers"
    case "not_configured":
        return "Linux VM not configured"
    default:
        let reason = ["not_created": "not created", "stopped": "stopped",
                      "needs_provisioning": "needs devup"][guest.status] ?? "unavailable"
        let last = guest.last_report_at.map { " · last read \(age($0, now: now))" } ?? ""
        return "Linux VM \(reason)\(last)"
    }
}

func taskText(_ task: ActiveTask) -> String {
    let cpu = task.cpu_percent.map { "\(Int($0.rounded()))%" } ?? "–"
    let limit = task.memory_limit.map { " of \(gigabytes($0))" } ?? ""
    let running = task.duration.map { " · \(Int($0) / 3600)h \(Int($0) % 3600 / 60)m" } ?? ""
    return "  \(task.name) · CPU \(cpu) · \(gigabytes(task.memory))\(limit)\(running)"
}

/// What the menu bar says about the VM: how much is running, or that it cannot tell.
func activityTitle(_ snapshot: Snapshot, now: Date) -> String? {
    if snapshot.guest.status == "not_configured" { return nil }
    guard snapshot.guest.status == "ok", isCurrent(snapshot, now: now),
          let active = snapshot.guest.workspaces?.active else { return "VM –" }
    return "\(active) active"
}

// MARK: - Refreshing

final class Model: ObservableObject {
    @Published var snapshot: Snapshot?
    @Published var failure: String?
    @Published var refreshing = false
    var changed: () -> Void = {}

    private var again = false

    func refresh() {
        if refreshing { again = true; return }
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
                if self.again {
                    self.again = false
                    self.refresh()
                }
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
        if UserDefaults.standard.bool(forKey: "taskNames") { arguments.append("--task-names") }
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

struct LimitRow: View {
    let label: String
    let limit: Limit
    let now: Date
    let color: Color

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text(label).foregroundColor(.secondary)
                Spacer()
                Text(limit.remaining(now).map { "\(Int($0.rounded(.down)))% left" } ?? "Unknown")
                    .fontWeight(.semibold).monospacedDigit()
            }
            if let remaining = limit.remaining(now) {
                ProgressView(value: remaining, total: 100)
                    .tint(remaining <= 20 ? .red : color)
                    .opacity(limit.current(now) == "stale" ? 0.5 : 1)
                    .accessibilityLabel(label + " remaining")
                if let reset = limit.resets_at {
                    Text("Resets \(clock(reset)) · \(limit.current(now))")
                        .foregroundColor(.secondary)
                }
                Text("Seen \(age(limit.observed_at, now: now)) · \(limit.source == "vm" ? "VM" : "Mac")")
                    .foregroundColor(.secondary)
            } else {
                Text(limit.current(now) == "expired" ? "Reset since last observation" : "No limit reported")
                    .foregroundColor(.secondary)
            }
        }
        .font(.caption)
    }
}

struct ProviderRow: View {
    let provider: Provider
    let snapshot: Snapshot
    let now: Date

    var color: Color { provider.id == "claude" ? .orange : .blue }

    var body: some View {
        VStack(alignment: .leading, spacing: 9) {
            Label(provider.name, systemImage: "circle.fill")
                .font(.headline).foregroundColor(color)
            LimitRow(label: "5-hour limit", limit: provider.limits.five_hour, now: now, color: color)
            LimitRow(label: "Weekly limit", limit: provider.limits.weekly, now: now, color: color)
            Text(tokenText(provider, snapshot: snapshot, now: now))
                .font(.caption).foregroundColor(.secondary)
        }
        .padding(10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.primary.opacity(0.05), in: RoundedRectangle(cornerRadius: 10))
    }
}

struct Widget: View {
    @ObservedObject var model: Model
    private let icon = Bundle.main.url(forResource: "DevMonitor", withExtension: "icns")
        .flatMap { NSImage(contentsOf: $0) }

    var body: some View {
        TimelineView(.periodic(from: .now, by: 30)) { context in
            VStack(alignment: .leading, spacing: 12) {
                HStack(spacing: 8) {
                    if let icon {
                        Image(nsImage: icon).resizable().frame(width: 32, height: 32)
                            .accessibilityHidden(true)
                    }
                    VStack(alignment: .leading, spacing: 2) {
                        Text("DevMonitor").font(.headline)
                        Text("AI usage & Linux resources").font(.caption2).foregroundColor(.secondary)
                    }
                    Spacer()
                    if model.refreshing { ProgressView().controlSize(.small) }
                }
                if let snapshot = model.snapshot {
                    if snapshot.providers.isEmpty {
                        Text("No local Claude or Codex activity found").font(.caption)
                    }
                    ForEach(snapshot.providers) { ProviderRow(provider: $0, snapshot: snapshot, now: context.date) }
                    Divider()
                    Label("Resources", systemImage: "server.rack").font(.headline)
                    Text(guestText(snapshot, now: context.date)).font(.caption).monospacedDigit()
                    Text("Last refreshed \(age(snapshot.generated_at, now: context.date))")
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
    func applicationDidFinishLaunching(_ notification: Notification) {
        item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        let symbol = NSImage(systemSymbolName: "waveform.path.ecg", accessibilityDescription: "DevMonitor")
        symbol?.isTemplate = true
        item.button?.image = symbol
        item.button?.imagePosition = .imageLeading
        item.button?.title = symbol == nil ? "DevMonitor" : ""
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
        // The first read waits for the answer so that a first alert is not dropped, but not for long.
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { _, _ in
            DispatchQueue.main.async { self.model.refresh() }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 10) { self.model.refresh() }
        let interval = refreshInterval()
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
        // Menu bar: the lowest fresh remainder per provider, or a dash. Stale values stay in the menu.
        let now = Date()
        let parts = (model.snapshot?.providers ?? []).map { provider -> String in
            let values = [provider.limits.five_hour, provider.limits.weekly]
                .filter { $0.current(now) == "fresh" }
                .compactMap { $0.remaining_percent }
            let text = values.min().map { "\(Int($0.rounded(.down)))%" } ?? "–"
            return "\(provider.name) \(text)"
        }
        var title = parts.isEmpty ? (item.button?.image == nil ? "DevMonitor" : "") : parts.joined(separator: "  ")
        if let snapshot = model.snapshot, let activity = activityTitle(snapshot, now: now) { title += (title.isEmpty ? "" : " · ") + activity }
        item.button?.title = (model.failure == nil ? "" : "! ") + title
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
                             tokenText(provider, snapshot: snapshot, now: now)].joined(separator: "\n"))
                menu.addItem(.separator())
            }
            information(guestText(snapshot, now: now))
            if defaults.bool(forKey: "taskNames"), isCurrent(snapshot, now: now),
               let tasks = snapshot.guest.active_tasks {
                tasks.forEach { information(taskText($0)) }
            }
            information("Last refreshed \(age(snapshot.generated_at, now: now))")
        }
        if let failure = model.failure { information("Refresh failed: \(failure)") }
        menu.addItem(.separator())
        func command(_ title: String, _ action: Selector, key: String = "", checked: Bool = false) {
            let entry = NSMenuItem(title: title, action: action, keyEquivalent: key)
            entry.target = self
            entry.state = checked ? .on : .off
            menu.addItem(entry)
        }
        if Bundle.main.url(forResource: "devctl-path", withExtension: "txt") != nil {
            command("Choose Linux Agent Terminal…", #selector(chooseGuestSession))
        }
        command("Refresh Now", #selector(refresh), key: "r")
        command(visible ? "Hide Widget" : "Show Widget", #selector(toggleVisible))
        command("Keep Widget on Top", #selector(toggleTop), checked: onTop)
        command("Show VM Task Names", #selector(toggleTaskNames), checked: defaults.bool(forKey: "taskNames"))
        command("Quit", #selector(quit), key: "q")
    }

    // Explicit action only. This inventory is not polled or stored.
    struct HerdrTarget: Decodable {
        let session: String
        let terminal: String
        let pane: String
        let provider: String
    }

    private func devctlPath() -> String? {
        guard let file = Bundle.main.url(forResource: "devctl-path", withExtension: "txt"),
              let path = try? String(contentsOf: file, encoding: .utf8).trimmingCharacters(in: .newlines),
              path.hasPrefix("/"), !path.contains("\n") else { return nil }
        return path
    }

    @objc func chooseGuestSession() {
        guard let path = devctlPath() else { return }
        DispatchQueue.global(qos: .userInitiated).async {
            let result = Result { () throws -> [HerdrTarget] in
                let process = Process()
                process.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
                process.arguments = ["-I", path, "herdr-targets"]
                let output = Pipe()
                process.standardOutput = output
                process.standardError = FileHandle.nullDevice
                process.standardInput = FileHandle.nullDevice
                try process.run()
                let watchdog = DispatchWorkItem { process.terminate() }
                DispatchQueue.global().asyncAfter(deadline: .now() + 40, execute: watchdog)
                let data = output.fileHandleForReading.readDataToEndOfFile()
                process.waitUntilExit()
                watchdog.cancel()
                guard process.terminationStatus == 0 else { throw CocoaError(.executableLoad) }
                return try JSONDecoder().decode([HerdrTarget].self, from: data)
            }
            DispatchQueue.main.async {
                switch result {
                case .success(let targets) where !targets.isEmpty:
                    self.selectTerminal(targets, path: path)
                default:
                    let alert = NSAlert()
                    alert.messageText = "No direct Linux agent terminal available"
                    alert.informativeText = "Open the attach-only Herdr picker or reconnect to a plain Linux shell. Neither starts or updates the VM."
                    alert.addButton(withTitle: "Herdr Picker")
                    alert.addButton(withTitle: "Plain Shell")
                    alert.addButton(withTitle: "Cancel")
                    let response = alert.runModal()
                    if response == .alertFirstButtonReturn { self.openGuest(path, arguments: ["--herdr"]) }
                    if response == .alertSecondButtonReturn { self.openGuest(path, arguments: []) }
                }
            }
        }
    }

    private func selectTerminal(_ targets: [HerdrTarget], path: String) {
        let alert = NSAlert()
        alert.messageText = "Connect to Linux agent"
        alert.informativeText = "Attaches to the selected terminal ID. Does not take over another client."
        let popup = NSPopUpButton(frame: NSRect(x: 0, y: 0, width: 350, height: 28))
        for target in targets {
            popup.addItem(withTitle: "\(target.session) · \(target.pane) · \(target.provider)")
        }
        alert.accessoryView = popup
        alert.addButton(withTitle: "Attach")
        alert.addButton(withTitle: "Cancel")
        guard alert.runModal() == .alertFirstButtonReturn,
              targets.indices.contains(popup.indexOfSelectedItem) else { return }
        let target = targets[popup.indexOfSelectedItem]
        openGuest(path, arguments: ["--terminal=\(target.session):\(target.terminal)"])
    }

    // Open a new terminal instead of typing into any previously focused window.
    private func openGuest(_ path: String, arguments: [String]) {
        func quote(_ value: String) -> String {
            "'" + value.replacingOccurrences(of: "'", with: "'\\''") + "'"
        }
        let command = (["exec", quote(path), "reconnect"] + arguments.map(quote)).joined(separator: " ")
        let source = """
        on run argv
          tell application "Terminal"
            do script (item 1 of argv)
            activate
          end tell
        end run
        """
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/osascript")
        process.arguments = ["-e", source, command]
        process.terminationHandler = { process in
            if process.terminationStatus != 0 {
                DispatchQueue.main.async { self.reportReconnectFailure() }
            }
        }
        do { try process.run() } catch { reportReconnectFailure() }
    }

    private func reportReconnectFailure() {
        let alert = NSAlert()
        alert.messageText = "Could not open the Linux Herdr picker"
        alert.informativeText = "Open a terminal and run devctl reconnect --herdr. The guest was not started."
        alert.runModal()
    }

    @objc func refresh() { model.refresh() }
    @objc func toggleVisible() { visible.toggle(); apply() }
    @objc func toggleTop() { onTop.toggle(); apply() }
    @objc func toggleTaskNames() {
        defaults.set(!defaults.bool(forKey: "taskNames"), forKey: "taskNames")
        model.refresh()
    }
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
