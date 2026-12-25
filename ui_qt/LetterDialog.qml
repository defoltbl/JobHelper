// LetterDialog: one window of the JobHelper app, created once in Main.qml as `letterDialog`.
// It uses names from Main.qml (theme, win, bridge, ticker and the other windows) through the QML context.
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Shapes
import QtQuick.Dialogs
import QtQuick.Effects

Dialog {
    id: letterDialog; objectName: "letterDialog"
    modal: true; anchors.centerIn: parent
    readonly property bool idle: busyIndex < 0 && !saving                 // neither Claude rewriting nor a save on its way: the text may change
    readonly property bool holdsWork: dirty || !idle                      // unsaved changes, Claude rewriting, or a save on its way
    closePolicy: holdsWork ? Popup.NoAutoClose : Popup.CloseOnEscape      // Esc must not throw away edits ...
    Shortcut { sequence: "Escape"; enabled: letterDialog.holdsWork && win.onTop(letterDialog)   // ... nor do nothing
               onActivated: letterDialog.tryClose() }
    enter: Transition { ParallelAnimation {
        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 200; easing.type: Easing.OutCubic }
        NumberAnimation { property: "scale"; from: 0.92; to: 1; duration: 380; easing.type: Easing.OutBack; easing.overshoot: 0.7 } } }
    exit: Transition { ParallelAnimation {
        NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 170; easing.type: Easing.InCubic }
        NumberAnimation { property: "scale"; from: 1; to: 0.96; duration: 170; easing.type: Easing.InCubic } } }
    Overlay.modal: Rectangle { color: win.dimColor; Behavior on opacity { NumberAnimation { duration: 200 } } }
    width: Math.min(760, win.width - 60); height: Math.min(760, win.height - 50)
    padding: 0
    property var meta: ({})
    property var texts: []                // the five paragraphs as edited
    property var original: []
    property int busyIndex: -1            // paragraph Claude is rewriting, -1 = none
    property string err: ""
    property var warnings: []
    property var facts: []                // Claude's check of the letter after a rewrite or a save (#149): its own lines
    property string info: ""
    readonly property bool dirty: JSON.stringify(texts) !== JSON.stringify(original)
    readonly property int words: texts.join(" ").split(/\s+/).filter(function (w) { return w !== ""; }).length
    ListModel { id: paraModel }
    function show(jobId) {
        var d = bridge.letterForEdit(jobId);
        if (!d || !d.ok) { ticker.text = (d && d.msg) ? d.msg : "This letter cannot be edited here."; return; }
        meta = d; original = d.paragraphs.slice(); texts = d.paragraphs.slice();
        paraModel.clear();
        for (var i = 0; i < texts.length; i++) paraModel.append({ body: texts[i] });
        busyIndex = -1; saving = false; err = ""; warnings = []; facts = []; info = ""; hintField.text = ""; confirmClose = false;
        letterFlick.contentY = 0;
        open();
    }
    property bool confirmClose: false     // Close was pressed once with changes that are not saved
    readonly property int hintMax: win.limits.letter_hint
    // Claude's check read the text before this change: its lines (a quote just removed) would mislead, so they go
    function setText(i, t) { var c = texts.slice(); c[i] = t; texts = c; confirmClose = false; facts = []; }
    function emptyOnes() {                // which paragraphs are empty, as "2 and 4"
        var out = [];
        for (var i = 0; i < texts.length; i++) if (("" + texts[i]).trim() === "") out.push(i + 1);
        return out.length === 0 ? "" : out.join(" and ");
    }
    // one rule for "not now": the text may not change while Claude rewrites or a save is on its way; "" when idle
    function busyRefusal(then) {
        if (busyIndex >= 0) return "Claude is still rewriting paragraph " + (busyIndex + 1) + ". Wait for it, then " + then + ".";
        return saving ? "The letter is still being saved. Wait for it, then " + then + "." : "";
    }
    function tryClose() {
        if (!idle) { info = ""; err = busyRefusal("close"); return; }
        if (dirty && !confirmClose) {
            confirmClose = true; info = "";
            err = "You changed the letter and did not save it. Press Save, or Close once more to discard the changes.";
            return;
        }
        close();
    }
    // the rewrite note at its limit: its box turns red and says so beside it, as long as it stays full
    readonly property bool hintFull: hintField.maximumLength > 0 && hintField.text.length >= hintField.maximumLength
    function rewrite(i) {
        // a rewrite during a save changed the window while the old text went to the file: they disagreed after the save
        if (!idle) { info = ""; err = busyRefusal("rewrite"); return; }
        if (("" + texts[i]).trim() === "") { info = ""; err = "Paragraph " + (i + 1) + " is empty. Write something for Claude to rewrite, or undo your changes."; return; }
        err = ""; info = ""; busyIndex = i;
        bridge.rewriteParagraph(meta.id, texts, i, hintField.text);
    }
    function save() {
        if (!idle) { info = ""; err = busyRefusal("save"); return; }        // not only the button: a second save or one during a rewrite
        err = ""; info = ""; confirmClose = false;
        var empty = emptyOnes();
        if (empty !== "") { err = "Paragraph " + empty + (empty.indexOf("and") > 0 ? " are" : " is") + " empty. A letter needs all " + texts.length + " paragraphs."; return; }
        saving = true; savedTexts = texts.slice(); info = "Saving the letter and its PDF…";
        bridge.saveLetter(meta.id, texts);                  // in the background (LibreOffice): the answer is onLetterSaved (#79)
    }
    property bool saving: false
    property var savedTexts: []
    function letterSaved(r) {
        saving = false;
        if (!r || !r.ok) { info = ""; err = (r && r.msg) ? r.msg : "The letter could not be saved."; return; }
        err = ""; original = savedTexts.slice(); warnings = r.warnings || []; facts = r.facts || [];     // a "still saving" line is over too
        info = warnings.length === 0 && facts.length === 0 ? "Saved. The Word file and the PDF are updated."
                                     : "Saved, with the notes below. The Word file and the PDF are updated.";
        detailDialog.refresh();
    }
    Connections { target: bridge
        function onLetterSaved(res) { if (letterDialog.visible && res.job_id === letterDialog.meta.id) letterDialog.letterSaved(res); }
        function onParagraphReady(res) {
            if (!letterDialog.visible || res.job_id !== letterDialog.meta.id) return;
            letterDialog.busyIndex = -1;
            if (res.ok) { paraModel.setProperty(res.index, "body", res.paragraph); letterDialog.setText(res.index, res.paragraph);
                          letterDialog.err = "";              // a "still rewriting" refusal is over too
                          letterDialog.facts = res.facts || [];
                          letterDialog.info = "Paragraph " + (res.index + 1) + " was rewritten. Read it, then Save or change it back."; }
            else letterDialog.err = "Paragraph " + (res.index + 1) + " was not rewritten: " + (res.msg || "unknown reason");
        } }
    background: Rectangle { radius: 16; color: theme.winbg; border.color: theme.line; border.width: 1
        FocusCatcher {} }
    contentItem: ColumnLayout {
        spacing: 0
        DialogHeader {
            ColumnLayout { Layout.fillWidth: true; spacing: 2
                DialogTitle { text: "Cover letter" }
                Text { Layout.fillWidth: true; wrapMode: Text.Wrap; color: theme.soft; font.pixelSize: 12; textFormat: Text.PlainText
                    text: (letterDialog.meta.company || "") + "  ·  " + (letterDialog.meta.title || letterDialog.meta.title_line || "") } }
            Text { objectName: "letterWords"; font.pixelSize: 12; font.bold: true
                color: (letterDialog.words < (letterDialog.meta.min_words || 0) || letterDialog.words > (letterDialog.meta.max_words || 9999)) ? theme.warn : theme.soft
                text: letterDialog.words + " words" }
            CloseButton { objectName: "letterX"; Layout.alignment: Qt.AlignTop; onClicked: letterDialog.tryClose() }
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: theme.line }
        Flickable {
            id: letterFlick
            Layout.fillWidth: true; Layout.fillHeight: true; clip: true
            contentHeight: letterCol.implicitHeight + 28; boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            FocusCatcher {}                // a press on empty space in the scroll area
            ColumnLayout {
                id: letterCol
                x: 16; y: 14; width: letterFlick.width - 32; spacing: 12
                Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: theme.faint; font.pixelSize: 11
                    text: "Only the five paragraphs are edited. The head, date, greeting, signature, fonts and layout stay as they are." }
                Repeater {
                    model: paraModel
                    ColumnLayout { Layout.fillWidth: true; spacing: 4
                        RowLayout { Layout.fillWidth: true; spacing: 8
                            Text { text: "Paragraph " + (index + 1) + "  ·  " + ["hook", "strongest evidence", "second theme", "learning and fit", "close"][index]
                                color: theme.faint; font.pixelSize: 10; font.bold: true; font.letterSpacing: 1.0; font.capitalization: Font.AllUppercase
                                Layout.fillWidth: true }
                            Text { color: theme.faint; font.pixelSize: 11
                                text: (letterDialog.texts[index] || "").split(/\s+/).filter(function (w) { return w !== ""; }).length + " words" }
                            SmallButton { objectName: "rewrite" + index
                                text: letterDialog.busyIndex === index ? "Rewriting…" : "Rewrite this paragraph"
                                enabled: letterDialog.idle; onClicked: letterDialog.rewrite(index) }
                        }
                        Rectangle { Layout.fillWidth: true; radius: 9; color: theme.inset; border.width: 1
                            border.color: pEdit.text.trim() === "" ? theme.crit : (pEdit.activeFocus ? theme.accent : theme.line)
                            implicitHeight: Math.max(44, pEdit.implicitHeight + 20)
                            opacity: letterDialog.busyIndex === index ? 0.5 : 1
                            BoxEdit { id: pEdit; objectName: "letterPara"; pad: 10
                                text: model.body
                                readOnly: letterDialog.busyIndex === index
                                color: theme.ink; font.pixelSize: 13; selectionColor: theme.accent
                                onTextChanged: if (text !== letterDialog.texts[index]) letterDialog.setText(index, text) }
                        }
                    }
                }
                RowLayout { Layout.fillWidth: true; spacing: 8
                    Text { text: "For a rewrite"; color: theme.soft; font.pixelSize: 12 }
                    TextField { id: hintField; objectName: "hintField"; Layout.fillWidth: true; implicitHeight: 30
                        placeholderText: "Optional: what should change? e.g. shorter, more about my main project"
                        placeholderTextColor: theme.faint; color: theme.ink; font.pixelSize: 12; selectByMouse: true
                        maximumLength: letterDialog.hintMax
                        background: Rectangle { radius: 8; color: theme.inset; border.width: 1
                            border.color: letterDialog.hintFull ? theme.crit : (hintField.activeFocus ? theme.accent : theme.line) }
                        // a single-line field stops taking letters at its limit: say so instead of going silent
                        onTextEdited: letterDialog.info = "" }
                    Text { objectName: "hintFull"; visible: letterDialog.hintFull; color: theme.crit; font.pixelSize: 11; font.bold: true
                        text: "Up to " + hintField.maximumLength + " characters." }
                }
                Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: theme.faint; font.pixelSize: 11
                    text: "A rewrite asks Claude " + win.limits.rewrite_calls + " times and uses your limit: once more to compare the letter with your CV. It follows your letter rules and your CV; nothing is saved until you press Save." }
                // a message can quote the model's paragraph or the posting: shown as plain text, never as markup
                Text { objectName: "letterErr"; visible: letterDialog.err !== ""; Layout.fillWidth: true; wrapMode: Text.WordWrap; textFormat: Text.PlainText
                    color: theme.crit; font.pixelSize: 12; font.bold: true; text: letterDialog.err }
                Text { objectName: "letterInfo"; visible: letterDialog.info !== ""; Layout.fillWidth: true; wrapMode: Text.WordWrap; textFormat: Text.PlainText
                    color: theme.good; font.pixelSize: 12; font.bold: true; text: letterDialog.info }
                Repeater { model: letterDialog.warnings
                    Text { objectName: "letterWarning"; Layout.fillWidth: true; wrapMode: Text.WordWrap; textFormat: Text.PlainText
                        color: theme.warn; font.pixelSize: 12; text: "• " + modelData } }
                Repeater { model: letterDialog.facts
                    Text { objectName: "letterFact"; Layout.fillWidth: true; wrapMode: Text.WrapAtWordBoundaryOrAnywhere; textFormat: Text.PlainText
                        color: theme.warn; font.pixelSize: 12; font.bold: index === 0 && letterDialog.facts.length > 1; text: modelData } }
            }
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: theme.line }
        DialogFooter {
            SmallButton { text: "Open in Word"; onClicked: win.openDoc("letter", detailDialog.job.letter || "") }
            SmallButton { text: "Undo my changes"; enabled: letterDialog.dirty && letterDialog.idle
                onClicked: { letterDialog.texts = letterDialog.original.slice();
                             for (var i = 0; i < letterDialog.original.length; i++) paraModel.setProperty(i, "body", letterDialog.original[i]);
                             letterDialog.err = ""; letterDialog.info = ""; } }
            Item { Layout.fillWidth: true }
            Text { visible: letterDialog.dirty; text: "not saved"; color: theme.warn; font.pixelSize: 11; font.bold: true }
            SmallButton { objectName: "letterClose"; text: "Close"; onClicked: letterDialog.tryClose() }
            PillButton { objectName: "letterSave"; primaryStyle: true; text: letterDialog.saving ? "Saving…" : "Save"
                enabled: letterDialog.dirty && letterDialog.idle; onClicked: letterDialog.save() }
        }
    }
}
