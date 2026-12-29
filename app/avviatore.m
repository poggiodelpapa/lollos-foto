// "Lollos Foto.app": fa partire il server del progetto, mostra l'interfaccia in una finestra sua (con WebKit, il
// motore web di macOS) e ferma tutto con Esci. Chiudere la finestra non chiude l'app: resta nel Dock.
//
// È un programma compilato (non uno script) perché macOS ricorda i permessi (Documenti, disco esterno) per app
// firmata. Il server riceve da qui una "pipe" come stdin: quando si chiude, anche per un blocco
// dell'avviatore, il server si ferma da solo (opzione --app in lollos/__main__.py).
// Si compila e si installa con app/crea-app.sh.
#ifdef PROVA
#import <dlfcn.h>
#endif
#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>

#ifdef PROVA  // al posto del suono di macOS per i tasti che nessuno ha gestito: una riga nel registro
@interface NSWindow (Prova) @end
@implementation NSWindow (Prova)
- (void)noResponderFor:(SEL)s { printf("  SUONO (%s)\n", sel_getName(s)); fflush(stdout); }
@end
#endif

// Lingua: quella scelta nelle Impostazioni di Lollos, altrimenti la prima tra le preferite del Mac che l'app conosce;
// per tutte le altre l'inglese (come lollos/i18n.py)
static BOOL inglese;
static NSString *T(NSString *it, NSString *en) { return inglese ? en : it; }
static void scegliLingua(NSString *scelta) {
    if ([@[@"it", @"en"] containsObject:scelta ?: @""]) { inglese = [scelta isEqual:@"en"]; return; }
    inglese = YES;
    for (NSString *l in NSLocale.preferredLanguages) {
        if ([l hasPrefix:@"it"]) { inglese = NO; return; }
        if ([l hasPrefix:@"en"]) return;
    }
}

@interface Avviatore : NSObject <NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate>
@end

@implementation Avviatore {
    NSString *_progetto, *_dati;
    NSURL *_url;
    NSTask *_server;
    NSPipe *_vita;
    id _attivita;
    dispatch_source_t _sigterm;
    BOOL _pronto, _chiudo, _senzaDomande;
    NSWindow *_finestra;
    WKWebView *_web;
    NSString *_python;
}

// ------------------------------------------------------------------ utilità

- (void)avviso:(NSString *)titolo testo:(NSString *)testo {
    NSAlert *a = [NSAlert new];
    a.messageText = titolo;
    a.informativeText = testo;
    [NSApp activateIgnoringOtherApps:YES];
    [a runModal];
}

- (NSString *)fileLog { return [_dati stringByAppendingPathComponent:@"app.log"]; }

- (NSString *)codaLog {
    NSString *s = [NSString stringWithContentsOfFile:self.fileLog encoding:NSUTF8StringEncoding error:nil] ?: @"";
    s = [s stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
    return s.length > 600 ? [@"…" stringByAppendingString:[s substringFromIndex:s.length - 600]] : s;
}

// Stato del server, oppure nil se non risponde o se su quella porta c'è un altro programma.
- (void)stato:(NSTimeInterval)attesa fatto:(void (^)(NSDictionary *))fatto {
    NSURLRequest *r = [NSURLRequest requestWithURL:[_url URLByAppendingPathComponent:@"api/status"]
                                       cachePolicy:NSURLRequestReloadIgnoringLocalCacheData timeoutInterval:attesa];
    [[NSURLSession.sharedSession dataTaskWithRequest:r completionHandler:^(NSData *d, NSURLResponse *x, NSError *e) {
        id j = d ? [NSJSONSerialization JSONObjectWithData:d options:0 error:nil] : nil;
        BOOL nostro = [j isKindOfClass:NSDictionary.class] && [j[@"app"] isEqual:@"Lollos Foto"];
        dispatch_async(dispatch_get_main_queue(), ^{ fatto(nostro ? j : nil); });
    }] resume];
}

// ------------------------------------------------------------------ finestra

- (void)creaFinestra {
    WKWebViewConfiguration *c = [WKWebViewConfiguration new];
    c.applicationNameForUserAgent = @"LollosFoto/1.0";
    c.mediaTypesRequiringUserActionForPlayback = WKAudiovisualMediaTypeNone;
    c.preferences.elementFullscreenEnabled = YES;  // presentazione a schermo intero
    _web = [[WKWebView alloc] initWithFrame:NSMakeRect(0, 0, 1320, 860) configuration:c];
    _web.navigationDelegate = self;
    _web.UIDelegate = self;
    _web.allowsBackForwardNavigationGestures = YES;

    _finestra = [[NSWindow alloc] initWithContentRect:_web.frame
        styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable | NSWindowStyleMaskResizable
        backing:NSBackingStoreBuffered defer:NO];
    _finestra.title = @"Lollos Foto";
    _finestra.releasedWhenClosed = NO;
    _finestra.delegate = self;
    _finestra.titlebarAppearsTransparent = YES;  // la barra prende il colore della pagina (tema chiaro o scuro)
    _finestra.contentMinSize = NSMakeSize(420, 480);
    _finestra.tabbingMode = NSWindowTabbingModeDisallowed;
    _finestra.collectionBehavior = NSWindowCollectionBehaviorFullScreenPrimary;
    _finestra.contentView = _web;
    [_finestra center];
    [_finestra setFrameAutosaveName:@"principale"];  // posizione e misura restano quelle dell'ultima volta
    [_web addObserver:self forKeyPath:@"underPageBackgroundColor" options:NSKeyValueObservingOptionInitial context:nil];
}

- (void)observeValueForKeyPath:(NSString *)k ofObject:(id)o change:(NSDictionary *)c context:(void *)x {
    NSColor *col = [_web.underPageBackgroundColor colorUsingColorSpace:NSColorSpace.sRGBColorSpace];
    if (!col) return;
    _finestra.backgroundColor = col;
    double luce = .299 * col.redComponent + .587 * col.greenComponent + .114 * col.blueComponent;
    NSAppearanceName nome = luce < .5 ? NSAppearanceNameDarkAqua : NSAppearanceNameAqua;
    // solo la barra del titolo: la pagina continua a vedere il tema del sistema
    [_finestra standardWindowButton:NSWindowCloseButton].superview.appearance = [NSAppearance appearanceNamed:nome];
}

- (void)apriPagina {
    if (!_finestra) {
        [self creaFinestra];
        [_web loadRequest:[NSURLRequest requestWithURL:_url]];
    }
    if (_finestra.miniaturized) [_finestra deminiaturize:nil];
    [_finestra makeKeyAndOrderFront:nil];
    [NSApp activateIgnoringOtherApps:YES];
}

- (BOOL)windowShouldClose:(NSWindow *)w {
    [_web pauseAllMediaPlaybackWithCompletionHandler:nil];
    return YES;
}

- (void)fuori:(NSURL *)u {  // nel browser predefinito
#ifdef PROVA
    printf("FUORI %s\n", u.absoluteString.UTF8String);
#else
    [NSWorkspace.sharedWorkspace openURL:u];
#endif
}

- (BOOL)nostro:(NSURL *)u {
    if (![u.scheme hasPrefix:@"http"]) return YES;  // blob:, data:, about:
    return [u.host isEqual:_url.host] && [u.port isEqual:_url.port];
}

- (void)webView:(WKWebView *)w decidePolicyForNavigationAction:(WKNavigationAction *)a decisionHandler:(void (^)(WKNavigationActionPolicy))ok {
    if (a.shouldPerformDownload) { ok(WKNavigationActionPolicyDownload); return; }
    if (a.targetFrame.isMainFrame && ![self nostro:a.request.URL]) {  // i siti esterni vanno nel browser
        [self fuori:a.request.URL];
        ok(WKNavigationActionPolicyCancel); return;
    }
    ok(WKNavigationActionPolicyAllow);
}

- (void)webView:(WKWebView *)w decidePolicyForNavigationResponse:(WKNavigationResponse *)r decisionHandler:(void (^)(WKNavigationResponsePolicy))ok {
    NSString *d = [r.response isKindOfClass:NSHTTPURLResponse.class] ? [(NSHTTPURLResponse *)r.response valueForHTTPHeaderField:@"Content-Disposition"] : nil;
    ok(!r.canShowMIMEType || [d hasPrefix:@"attachment"] ? WKNavigationResponsePolicyDownload : WKNavigationResponsePolicyAllow);
}

- (WKWebView *)webView:(WKWebView *)w createWebViewWithConfiguration:(WKWebViewConfiguration *)c forNavigationAction:(WKNavigationAction *)a windowFeatures:(WKWindowFeatures *)f {
    if ([a.request.URL.scheme hasPrefix:@"http"]) [self fuori:a.request.URL];
    return nil;
}

- (void)webView:(WKWebView *)w didFailProvisionalNavigation:(WKNavigation *)n withError:(NSError *)e {
    // il server a cui ero agganciata (quello di avvia.command) è stato chiuso: ne avvio uno mio
    if ([e.domain isEqual:NSURLErrorDomain] && e.code == NSURLErrorCannotConnectToHost && !_server && !_chiudo) [self avviaServer];
}

- (void)webViewWebContentProcessDidTerminate:(WKWebView *)w { [w reload]; }

// ---- download: in Download, senza mai sovrascrivere

- (void)webView:(WKWebView *)w navigationAction:(WKNavigationAction *)a didBecomeDownload:(WKDownload *)d { d.delegate = self; }
- (void)webView:(WKWebView *)w navigationResponse:(WKNavigationResponse *)r didBecomeDownload:(WKDownload *)d { d.delegate = self; }

- (void)download:(WKDownload *)d decideDestinationUsingResponse:(NSURLResponse *)r suggestedFilename:(NSString *)nome completionHandler:(void (^)(NSURL *))ok {
    NSFileManager *fm = NSFileManager.defaultManager;
    NSURL *dir = [fm URLForDirectory:NSDownloadsDirectory inDomain:NSUserDomainMask appropriateForURL:nil create:YES error:nil];
    NSURL *u = [dir URLByAppendingPathComponent:nome];
    for (int i = 2; [fm fileExistsAtPath:u.path]; i++)
        u = [dir URLByAppendingPathComponent:[[NSString stringWithFormat:@"%@ (%d)", nome.stringByDeletingPathExtension, i] stringByAppendingPathExtension:nome.pathExtension]];
    ok(u);
}

- (void)downloadDidFinish:(WKDownload *)d { [NSApp requestUserAttention:NSInformationalRequest]; }

- (void)download:(WKDownload *)d didFailWithError:(NSError *)e resumeData:(NSData *)x {
    [self avviso:T(@"Salvataggio non riuscito", @"Could not save") testo:e.localizedDescription];
}

// ---- comandi dei menu

- (void)ricarica:(id)x { if (_web.URL) [_web reload]; else [_web loadRequest:[NSURLRequest requestWithURL:_url]]; }
- (void)indietro:(id)x { [_web goBack]; }
- (void)avanti:(id)x { [_web goForward]; }
- (void)ingrandisci:(id)x { _web.pageZoom = MIN(2, _web.pageZoom + .1); }
- (void)riduci:(id)x { _web.pageZoom = MAX(.5, _web.pageZoom - .1); }
- (void)normale:(id)x { _web.pageZoom = 1; }
- (void)nelBrowser:(id)x { if (_pronto) [self fuori:_web.URL ?: _url]; }

// ------------------------------------------------------------------ avvio

- (void)applicationDidFinishLaunching:(NSNotification *)n {
    scegliLingua(nil);
    [self creaMenu];
    signal(SIGTERM, SIG_IGN);
    _sigterm = dispatch_source_create(DISPATCH_SOURCE_TYPE_SIGNAL, SIGTERM, 0, dispatch_get_main_queue());
    dispatch_source_set_event_handler(_sigterm, ^{
        self->_senzaDomande = YES;
        // non da dentro la coda principale: resterebbe bloccata, e la risposta di fermaServer non arriverebbe mai
        [NSApp performSelector:@selector(terminate:) withObject:nil afterDelay:0];
    });
    dispatch_resume(_sigterm);

    _progetto = [NSBundle.mainBundle objectForInfoDictionaryKey:@"LollosProgetto"];
    NSString *altri = NSProcessInfo.processInfo.environment[@"LOLLOS_DATA"];
    _dati = altri.length ? altri : [_progetto stringByAppendingPathComponent:@"cache"];

    // la prima volta è questa lettura a far comparire la richiesta di accesso a Documenti
    NSError *err = nil;
    NSArray *dentro = [NSFileManager.defaultManager contentsOfDirectoryAtPath:_progetto error:&err];
    if (!dentro) {
        BOOL negato = err.code == NSFileReadNoPermissionError;
        [self avviso:negato ? T(@"Manca il permesso per la cartella Documenti", @"No permission for the Documents folder")
                            : T(@"Non trovo la cartella di Lollos Foto", @"The Lollos Foto folder cannot be found")
               testo:negato ? T(@"Attivalo in Impostazioni di Sistema → Privacy e sicurezza → File e cartelle → Lollos Foto, poi riapri l'app.",
                                @"Turn it on in System Settings → Privacy & Security → Files and Folders → Lollos Foto, then open the app again.")
                            : [NSString stringWithFormat:T(@"Dovrebbe essere in:\n%@\n\nSe l'hai spostata, apri app/crea-app.sh dalla nuova posizione per ricreare l'app.",
                                                           @"It should be in:\n%@\n\nIf you moved it, run app/crea-app.sh from the new location to build the app again."), _progetto]];
        _chiudo = YES; [NSApp terminate:nil]; return;
    }
    _python = [_progetto stringByAppendingPathComponent:@".venv/bin/python"];
    if (![NSFileManager.defaultManager isExecutableFileAtPath:_python]) {
        [self avviso:T(@"Ambiente Python da preparare", @"The Python environment is not ready")
               testo:T(@"Apri una volta avvia.command nella cartella del progetto: lo prepara da solo. Poi riapri l'app.",
                       @"Open avvia.command in the project folder once: it sets everything up. Then open the app again.")];
        _chiudo = YES; [NSApp terminate:nil]; return;
    }
    NSInteger porta = 8377;
    NSData *c = [NSData dataWithContentsOfFile:[_dati stringByAppendingPathComponent:@"config.json"]];
    id cfg = c ? [NSJSONSerialization JSONObjectWithData:c options:0 error:nil] : nil;
    if ([cfg isKindOfClass:NSDictionary.class] && [cfg[@"port"] integerValue] > 0) porta = [cfg[@"port"] integerValue];
    if ([cfg isKindOfClass:NSDictionary.class] && [cfg[@"language"] isKindOfClass:NSString.class]) { scegliLingua(cfg[@"language"]); [self creaMenu]; }
    _url = [NSURL URLWithString:[NSString stringWithFormat:@"http://127.0.0.1:%ld/", (long)porta]];

    [self stato:2 fatto:^(NSDictionary *s) {
        if (s) { self->_pronto = YES; [self apriPagina]; }  // già avviato da avvia.command: uso quello, e uscendo lo lascio acceso
        else [self avviaServer];
    }];
}

- (void)avviaServer {
    _pronto = NO;
    [NSFileManager.defaultManager createDirectoryAtPath:_dati withIntermediateDirectories:YES attributes:nil error:nil];
    [NSFileManager.defaultManager createFileAtPath:self.fileLog contents:nil attributes:nil];
    NSFileHandle *log = [NSFileHandle fileHandleForWritingAtPath:self.fileLog] ?: NSFileHandle.fileHandleWithNullDevice;
    NSMutableDictionary *env = NSProcessInfo.processInfo.environment.mutableCopy;
    env[@"PATH"] = @"/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin";  // exiftool, ffmpeg, adb
    env[@"PYTHONUNBUFFERED"] = @"1";
    if (!env[@"LANG"]) env[@"LANG"] = @"it_IT.UTF-8";

    _vita = [NSPipe pipe];
    _server = [NSTask new];
    _server.executableURL = [NSURL fileURLWithPath:_python];
    _server.arguments = @[@"-m", @"lollos", @"--no-browser", @"--app"];
    _server.currentDirectoryURL = [NSURL fileURLWithPath:_progetto];
    _server.environment = env;
    _server.standardInput = _vita;
    _server.standardOutput = log;
    _server.standardError = log;
    __weak Avviatore *io = self;
    _server.terminationHandler = ^(NSTask *t) { dispatch_async(dispatch_get_main_queue(), ^{ [io serverFinito]; }); };
    NSError *err = nil;
    if (![_server launchAndReturnError:&err]) {
        [self avviso:T(@"Lollos Foto non è partito", @"Lollos Foto did not start") testo:err.localizedDescription];
        _server = nil; _chiudo = YES; [NSApp terminate:nil]; return;
    }
    // un'analisi lunga non deve rallentare solo perché l'app è in secondo piano
    _attivita = [NSProcessInfo.processInfo beginActivityWithOptions:NSActivityUserInitiatedAllowingIdleSystemSleep reason:@"Server di Lollos Foto"];
    [self aspettaPronto];
}

- (void)aspettaPronto {
    if (_chiudo || !_server.running) return;
    [self stato:2 fatto:^(NSDictionary *s) {
        if (s) {
            self->_pronto = YES;
            if (self->_web) [self->_web loadRequest:[NSURLRequest requestWithURL:self->_url]];
            [self apriPagina]; return;
        }
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 300 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^{ [self aspettaPronto]; });
    }];
}

- (void)serverFinito {
    if (_chiudo) return;
    _chiudo = YES;
    [self avviso:_pronto ? T(@"Lollos Foto si è fermato", @"Lollos Foto has stopped") : T(@"Lollos Foto non è partito", @"Lollos Foto did not start")
           testo:[NSString stringWithFormat:T(@"%@\n\nDettagli in %@", @"%@\n\nDetails in %@"), self.codaLog, self.fileLog]];
    [NSApp terminate:nil];
}

// clic sull'icona nel Dock (o nel launcher) con l'app già aperta
- (BOOL)applicationShouldHandleReopen:(NSApplication *)a hasVisibleWindows:(BOOL)v {
    if (_pronto) [self apriPagina];
    return NO;
}

- (void)apri:(id)x { if (_pronto) [self apriPagina]; }
- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)a { return NO; }
- (BOOL)applicationSupportsSecureRestorableState:(NSApplication *)a { return YES; }

// ------------------------------------------------------------------ chiusura

- (NSApplicationTerminateReply)applicationShouldTerminate:(NSApplication *)a {
    if (_chiudo || !_server.running) return NSTerminateNow;
    if (!_pronto || _senzaDomande) { [self fermaServer]; return NSTerminateLater; }
    [self stato:2 fatto:^(NSDictionary *s) {
        if ([s[@"job"] isKindOfClass:NSDictionary.class] && [s[@"job"][@"running"] boolValue]) {
            NSAlert *d = [NSAlert new];
            d.messageText = T(@"Lollos Foto sta ancora lavorando", @"Lollos Foto is still working");
            d.informativeText = T(@"C'è un'analisi o un import in corso. Se esci si interrompe: le foto già fatte restano, e la prossima volta si riprende da lì.",
                                  @"Photos are being analysed or imported. If you quit, this stops: the photos already done are kept, and next time it resumes from there.");
            [d addButtonWithTitle:T(@"Continua a lavorare", @"Keep working")];
            [d addButtonWithTitle:T(@"Esci lo stesso", @"Quit anyway")];
            [NSApp activateIgnoringOtherApps:YES];
            if ([d runModal] == NSAlertFirstButtonReturn) { [NSApp replyToApplicationShouldTerminate:NO]; return; }
        }
        [self fermaServer];
    }];
    return NSTerminateLater;
}

- (void)fermaServer {
    _chiudo = YES;
    [_vita.fileHandleForWriting closeFile];  // il server lo vede, svuota le cache di sessione ed esce
    NSTask *t = _server;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        for (int i = 0; i < 100 && t.running; i++) usleep(100000);  // al massimo 10 secondi
        if (t.running) kill(t.processIdentifier, SIGKILL);
        dispatch_async(dispatch_get_main_queue(), ^{ [NSApp replyToApplicationShouldTerminate:YES]; });
    });
}

- (NSMenu *)menu:(NSString *)titolo {
    NSMenuItem *v = [NSApp.mainMenu addItemWithTitle:titolo action:nil keyEquivalent:@""];
    return v.submenu = [[NSMenu alloc] initWithTitle:titolo];
}

- (void)creaMenu {
    NSApp.mainMenu = [NSMenu new];
    NSMenu *m = [self menu:@"Lollos Foto"];
    [m addItemWithTitle:T(@"Nascondi Lollos Foto", @"Hide Lollos Foto") action:@selector(hide:) keyEquivalent:@"h"];
    [m addItem:NSMenuItem.separatorItem];
    [m addItemWithTitle:T(@"Esci da Lollos Foto", @"Quit Lollos Foto") action:@selector(terminate:) keyEquivalent:@"q"];

    m = [self menu:T(@"Modifica", @"Edit")];
    [m addItemWithTitle:T(@"Annulla", @"Undo") action:@selector(undo:) keyEquivalent:@"z"];
    [m addItemWithTitle:T(@"Ripristina", @"Redo") action:@selector(redo:) keyEquivalent:@"Z"];
    [m addItem:NSMenuItem.separatorItem];
    [m addItemWithTitle:T(@"Taglia", @"Cut") action:@selector(cut:) keyEquivalent:@"x"];
    [m addItemWithTitle:T(@"Copia", @"Copy") action:@selector(copy:) keyEquivalent:@"c"];
    [m addItemWithTitle:T(@"Incolla", @"Paste") action:@selector(paste:) keyEquivalent:@"v"];
    [m addItemWithTitle:T(@"Seleziona tutto", @"Select All") action:@selector(selectAll:) keyEquivalent:@"a"];

    m = [self menu:T(@"Vista", @"View")];
    [m addItemWithTitle:T(@"Indietro", @"Back") action:@selector(indietro:) keyEquivalent:@"["].target = self;
    [m addItemWithTitle:T(@"Avanti", @"Forward") action:@selector(avanti:) keyEquivalent:@"]"].target = self;
    [m addItemWithTitle:T(@"Ricarica", @"Reload") action:@selector(ricarica:) keyEquivalent:@"r"].target = self;
    [m addItem:NSMenuItem.separatorItem];
    [m addItemWithTitle:T(@"Ingrandisci", @"Zoom In") action:@selector(ingrandisci:) keyEquivalent:@"+"].target = self;
    [m addItemWithTitle:T(@"Riduci", @"Zoom Out") action:@selector(riduci:) keyEquivalent:@"-"].target = self;
    [m addItemWithTitle:T(@"Dimensione normale", @"Actual Size") action:@selector(normale:) keyEquivalent:@"0"].target = self;
    [m addItem:NSMenuItem.separatorItem];
    [m addItemWithTitle:T(@"Schermo intero", @"Full Screen") action:@selector(toggleFullScreen:) keyEquivalent:@"f"].keyEquivalentModifierMask =
        NSEventModifierFlagCommand | NSEventModifierFlagControl;
    [m addItemWithTitle:T(@"Apri nel browser", @"Open in Browser") action:@selector(nelBrowser:) keyEquivalent:@""].target = self;

    m = [self menu:T(@"Finestra", @"Window")];
    [m addItemWithTitle:@"Lollos Foto" action:@selector(apri:) keyEquivalent:@"1"].target = self;
    [m addItemWithTitle:T(@"Contrai", @"Minimise") action:@selector(performMiniaturize:) keyEquivalent:@"m"];
    [m addItemWithTitle:T(@"Chiudi", @"Close") action:@selector(performClose:) keyEquivalent:@"w"];
}

#ifdef PROVA  // solo per le prove: esegue passi JavaScript nella finestra e salva un'immagine per passo
- (void)prova:(NSArray *)passi indice:(NSUInteger)i cartella:(NSString *)dir {
    if (i >= passi.count) { printf("FINE\n"); fflush(stdout); return; }
    NSString *az = passi[i][@"azione"];
    if (az) {
        if ([az isEqual:@"chiudi"]) [_finestra performClose:nil];
        if ([az isEqual:@"riapri"]) [self applicationShouldHandleReopen:NSApp hasVisibleWindows:NO];
        if ([az isEqual:@"ricarica"]) [self ricarica:nil];
        if ([az isEqual:@"schermo:"]) {  // i pixel veri della finestra, come li compone macOS (WebKit compreso)
            CGImageRef (*cattura)(CGRect, uint32_t, uint32_t, uint32_t) = dlsym(RTLD_DEFAULT, "CGWindowListCreateImage");
            CGImageRef im = cattura ? cattura(CGRectNull, 1 << 3, (uint32_t)_finestra.windowNumber, 1 << 0) : NULL;
            if (im) {
                NSBitmapImageRep *r = [[NSBitmapImageRep alloc] initWithCGImage:im];
                [[r representationUsingType:NSBitmapImageFileTypePNG properties:@{}] writeToFile:[dir stringByAppendingFormat:@"/%@-schermo.png", passi[i][@"nome"]] atomically:YES];
                CGImageRelease(im);
            } else printf("cattura non riuscita\n");
        }
        if ([az hasPrefix:@"tasto:"]) {
            NSString *t = [az substringFromIndex:6]; unsigned short cod = 0;
            NSDictionary *speciali = @{@" ": @[@49, @" "], @"esc": @[@53, @"\x1b"], @"sinistra": @[@123, @"\uF702"], @"destra": @[@124, @"\uF703"],
                                       @"giu": @[@125, @"\uF701"], @"su": @[@126, @"\uF700"], @"p": @[@35, @"p"], @"i": @[@34, @"i"], @"x": @[@7, @"x"]};
            if (speciali[t]) { cod = [speciali[t][0] unsignedShortValue]; t = speciali[t][1]; }
            printf("tasto %s\n", [passi[i][@"nome"] UTF8String]); fflush(stdout);
            NSWindow *w = NSApp.keyWindow ?: _finestra;
            for (int k = 0; k < 2; k++)
                [NSApp postEvent:[NSEvent keyEventWithType:k ? NSEventTypeKeyUp : NSEventTypeKeyDown location:NSZeroPoint modifierFlags:cod > 122 ? NSEventModifierFlagFunction | NSEventModifierFlagNumericPad : 0
                    timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:w.windowNumber context:nil characters:t
                    charactersIgnoringModifiers:t isARepeat:NO keyCode:cod] atStart:NO];
        }
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, [passi[i][@"attesa"] doubleValue] * NSEC_PER_SEC), dispatch_get_main_queue(), ^{
            NSView *v = self->_finestra.contentView.superview;
            NSBitmapImageRep *b = [v bitmapImageRepForCachingDisplayInRect:v.bounds];
            [v cacheDisplayInRect:v.bounds toBitmapImageRep:b];
            [[b representationUsingType:NSBitmapImageFileTypePNG properties:@{}] writeToFile:[dir stringByAppendingFormat:@"/%@-cornice.png", passi[i][@"nome"]] atomically:YES];
            printf("%s: finestra %s, server mio %s, pagina %s\n", [passi[i][@"nome"] UTF8String], self->_finestra.visible ? "visibile" : "nascosta",
                   self->_server.running ? "si" : "no", self->_web.title.UTF8String); fflush(stdout);
            [self prova:passi indice:i + 1 cartella:dir];
        });
        return;
    }
    [_web callAsyncJavaScript:passi[i][@"js"] arguments:@{} inFrame:nil inContentWorld:WKContentWorld.pageWorld completionHandler:^(id v, NSError *e) {
        printf("%s: %s\n", [passi[i][@"nome"] UTF8String], [[NSString stringWithFormat:@"%@", e ? e.userInfo : v] UTF8String]); fflush(stdout);
        [self->_web takeSnapshotWithConfiguration:nil completionHandler:^(NSImage *im, NSError *x) {
            NSBitmapImageRep *b = [NSBitmapImageRep imageRepWithData:im.TIFFRepresentation];
            [[b representationUsingType:NSBitmapImageFileTypePNG properties:@{}] writeToFile:[dir stringByAppendingFormat:@"/%@.png", passi[i][@"nome"]] atomically:YES];
            [self prova:passi indice:i + 1 cartella:dir];
        }];
    }];
}
- (void)webView:(WKWebView *)w didFinishNavigation:(WKNavigation *)n {
    static BOOL fatto; if (fatto) return; fatto = YES;
    NSString *f = @(getenv("PROVA_PASSI"));
    [self prova:[NSJSONSerialization JSONObjectWithData:[NSData dataWithContentsOfFile:f] options:0 error:nil] indice:0 cartella:f.stringByDeletingLastPathComponent];
}
#endif

@end

int main(void) {
    @autoreleasepool {
        NSApplication *app = NSApplication.sharedApplication;
        Avviatore *d = [Avviatore new];
        app.delegate = d;
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        [app run];
    }
    return 0;
}
