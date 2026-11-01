import SwiftUI
import WebKit
import AppKit
import UniformTypeIdentifiers

final class Engine: ObservableObject {
    @Published var url: URL?
    @Published var error: String?
    var process: Process?
    var timer: Timer?
    var ready: URL?
    var checking = false
    weak var webView: WKWebView?
    let storage = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("Poker Intelligence")
    init() { start() }
    func start() {
        stop(); error = nil; url = nil
        do {
            try FileManager.default.createDirectory(at: storage, withIntermediateDirectories: true)
            let token = UUID().uuidString
            let readyFile = FileManager.default.temporaryDirectory.appendingPathComponent("poker-\(token).json")
            ready = readyFile
            let child = Process()
            guard let resource = Bundle.main.resourceURL else { throw NSError(domain:"Poker",code:1) }
            child.executableURL = resource.appendingPathComponent("PokerServer/PokerServer")
            child.arguments = ["--data-dir",storage.path,"--ready-file",readyFile.path,"--token",token]
            let log = storage.appendingPathComponent("engine.log")
            if !FileManager.default.fileExists(atPath: log.path) { FileManager.default.createFile(atPath: log.path,contents:nil) }
            let handle = try FileHandle(forWritingTo:log);try handle.seekToEnd()
            child.standardOutput = handle; child.standardError = handle
            try child.run();process = child
            let started = Date()
            timer = Timer.scheduledTimer(withTimeInterval:0.2,repeats:true) { [weak self] _ in
                guard let self = self else { return }
                if !child.isRunning || Date().timeIntervalSince(started) > 40 {
                    self.error = "The local engine could not start. Open the data folder to inspect engine.log, then retry."
                    self.timer?.invalidate();return
                }
                guard !self.checking, let data = try? Data(contentsOf:readyFile),
                      let info = try? JSONSerialization.jsonObject(with:data) as? [String:Any],
                      info["token"] as? String == token, let port = info["port"] as? Int,
                      let base = URL(string:"http://127.0.0.1:\(port)") else { return }
                self.checking = true
                URLSession.shared.dataTask(with:base.appendingPathComponent("api/health")) { _, response, _ in
                    DispatchQueue.main.async {
                        self.checking = false
                        if (response as? HTTPURLResponse)?.statusCode == 200 {
                            self.url = base;self.timer?.invalidate()
                        }
                    }
                }.resume()
            }
        } catch { self.error = "The app could not open its local data folder or engine: \(error.localizedDescription)" }
    }
    func stop() {
        timer?.invalidate();timer = nil
        if let process = process, process.isRunning { process.terminate() }
        process = nil
        if let ready = ready { try? FileManager.default.removeItem(at:ready) }
        checking = false
    }
    func showStorage() { NSWorkspace.shared.open(storage) }
}

struct Desk: NSViewRepresentable {
    @ObservedObject var engine: Engine
    let url: URL
    class Coordinator: NSObject, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
        let origin: URL
        init(_ origin: URL) { self.origin = origin }
        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy)->Void) {
            guard let url = action.request.url else { decisionHandler(.cancel);return }
            if action.shouldPerformDownload { decisionHandler(.download);return }
            if url.scheme == "blob" || (url.scheme == origin.scheme && url.host == origin.host && url.port == origin.port) { decisionHandler(.allow) }
            else { decisionHandler(.cancel); if action.navigationType == .linkActivated { NSWorkspace.shared.open(url) } }
        }
        func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) { download.delegate = self }
        func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String, completionHandler: @escaping (URL?)->Void) {
            let panel = NSSavePanel();panel.nameFieldStringValue = suggestedFilename;panel.allowedContentTypes = [.json]
            panel.begin { result in completionHandler(result == .OK ? panel.url : nil) }
        }
        func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?)->Void) {
            let panel = NSOpenPanel();panel.allowsMultipleSelection = false;panel.canChooseDirectories = false
            panel.begin { result in completionHandler(result == .OK ? panel.urls : nil) }
        }
    }
    func makeCoordinator()->Coordinator { Coordinator(url) }
    func makeNSView(context:Context)->WKWebView {
        let view = WKWebView();view.navigationDelegate = context.coordinator;view.uiDelegate = context.coordinator
        view.setValue(false,forKey:"drawsBackground");engine.webView = view
        view.load(URLRequest(url:url));return view
    }
    func updateNSView(_ view:WKWebView,context:Context) {}
}

class AppDelegate: NSObject, NSApplicationDelegate {
    weak var engine: Engine?
    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication)->Bool { true }
    func applicationWillTerminate(_ notification:Notification) { engine?.stop() }
}

@main struct PokerIntelligence: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) var delegate
    @StateObject var engine = Engine()
    var body: some Scene {
        WindowGroup("Poker Intelligence") {
            Group {
                if let url = engine.url { Desk(engine:engine,url:url) }
                else if let error = engine.error {
                    VStack(spacing:16) { Text("Poker Intelligence").font(.title);Text(error).frame(maxWidth:420)
                        Button("Retry") { engine.start() };Button("Open data folder") { engine.showStorage() }
                    }.padding(32)
                } else { VStack(spacing:16) { ProgressView();Text("Opening your poker desk…") } }
            }.frame(minWidth:800,minHeight:600).onAppear { delegate.engine = engine }
        }.defaultSize(width:1320,height:900).commands {
            CommandGroup(after:.newItem) { Button("Reload desk") { engine.webView?.reload() }.keyboardShortcut("r") }
            CommandGroup(after:.appSettings) { Button("Open data folder") { engine.showStorage() }.keyboardShortcut("d",modifiers:[.command,.shift]) }
            CommandGroup(replacing:.help) { Button("Poker Intelligence help") { engine.webView?.evaluateJavaScript("document.querySelector('[aria-label=\"Help\"]')?.click()") }.keyboardShortcut("?",modifiers:.command) }
        }
    }
}
