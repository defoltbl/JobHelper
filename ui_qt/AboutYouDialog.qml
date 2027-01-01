// AboutYouDialog: one window of the JobHelper app, created once in Main.qml as `aboutDialog`.
// The few facts about you that the app may state besides your CV: the salary you ask for, your right to work, when you
// can start, and what you really did in each job. What the app says about them (the date a form gets, the usual answers,
// its own salary estimate, a box for each job of My details) comes from the back end (about_you.AboutYou).
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Shapes
import QtQuick.Dialogs
import QtQuick.Effects

Dialog {
    id: aboutDialog; objectName: "aboutDialog"
    modal: true; anchors.centerIn: parent
    closePolicy: Popup.NoAutoClose        // Esc goes through tryClose, so changes are never thrown away unasked
    Shortcut { sequence: "Escape"; enabled: win.onTop(aboutDialog); onActivated: aboutDialog.tryClose() }
    enter: Transition { ParallelAnimation {
        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 200; easing.type: Easing.OutCubic }
        NumberAnimation { property: "scale"; from: 0.92; to: 1; duration: 380; easing.type: Easing.OutBack; easing.overshoot: 0.7 } } }
    exit: Transition { ParallelAnimation {
        NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 170; easing.type: Easing.InCubic }
        NumberAnimation { property: "scale"; from: 1; to: 0.96; duration: 170; easing.type: Easing.InCubic } } }
    Overlay.modal: Rectangle { color: win.dimColor; Behavior on opacity { NumberAnimation { duration: 200 } } }
    width: Math.min(580, win.width - 80)
    height: Math.min(780, win.height - 80)
    padding: 0

    property var info: ({})               // what the back end sends: values, right_choices, start, estimates, boxes, …
    property var myLetters: ({})
    Blame { id: aboutBlame }
    property alias err: aboutBlame.text   // the red line under the window; aboutBlame.box is the box it is about
    property string payErr: ""
    property string payBox: ""            // which box of "A different figure for" the fault is about: "role", "amount" or ""
    property bool numberFault: false      // the red line is about a number box: it is checked again as the box is edited
    function recheckNumbers() {           // a number put right: its line goes; another one still wrong: its line stays
        if (!numberFault) return;
        var w = numberProblem(); numberFault = w !== ""; aboutBlame.say(w, "");
    }
    // the same for a fault Save named: put right, its line goes; another one left, the line names that one (#67)
    property bool problemSaid: false
    function recheckProblem() {
        if (!problemSaid) return;
        var p = problem(); problemSaid = p.text !== ""; aboutBlame.say(p.text, p.box);
    }
    onPayTickChanged: recheckProblem()
    onNotesTickChanged: recheckProblem()      // after a box's own "err = ''": a fault Save named that is still there stays said
    property bool confirmClose: false
    property string loaded: ""            // what was there when the window opened, to know whether anything changed
    property var start: ({ ok: true, text: "" })
    readonly property int notesMax: info.max_notes || win.limits.experience_notes
    property int notesTick: 0             // a box's text changed: count again
    // how long the notes are as the app reads them, job names included: the back end counts (WorkNotes.size), so the
    // count here and the check when saving always agree
    readonly property int notesSize: { notesTick; boxModel.count; return bridge.workNotesSize(collect().about_jobs, generalField.text.trim()); }
    ListModel { id: payModel }            // a figure of its own for some kinds of role: { role, amount }
    ListModel { id: boxModel }            // a note for each job: { job, notes, earlier }

    function show() { open(); }
    function load() {
        problemSaid = false;                  // a new look: no fault of an earlier Save is said again
        info = bridge.aboutYou();
        myLetters = bridge.myLetters();
        salarySpin.value = info.salary_target || 0;
        var cur = info.currencies || ["CZK"];
        currencyCombo.model = cur;
        currencyCombo.currentIndex = Math.max(0, cur.indexOf(info.salary_currency || "CZK"));
        payModel.clear();
        (info.salary_by_role || []).forEach(function (e) { payModel.append({ role: String(e.role), amount: Number(e.amount) }); });
        savedPay = JSON.stringify(payLines()); payNote = "";
        payRole.text = ""; payAmount.value = 0;
        rightField.text = info.about_right_to_work || "";
        startField.text = info.about_start || "";
        start = info.start || ({ ok: true, text: "" });
        boxModel.clear();
        (info.boxes || []).forEach(function (b) { boxModel.append({ job: String(b.job), from: String(b.from || ""), notes: String(b.notes || ""),
                                                                    earlier: b.earlier === true, removed: b.removed === true }); });
        generalField.text = info.general || "";
        err = ""; payErr = ""; payBox = ""; estimateErr = ""; confirmClose = false; numberFault = false; removeAsked = -1;
        salarySpin.flagged = false; payAmount.flagged = false;     // a red box from the last time never stays
        loaded = JSON.stringify(collect());
        aboutSink.forceActiveFocus();
        if (aboutScroll && aboutScroll.contentItem) { aboutScroll.contentItem.cancelFlick(); aboutScroll.contentItem.contentY = 0; }
    }
    onAboutToShow: load()
    onClosed: { confirmClose = false; loaded = ""; }

    function collect() {                  // what Save stores: only the About you facts
        var pay = payLines(), jobs = [];
        for (var j = 0; j < boxModel.count; j++) {
            var b = boxModel.get(j), text = String(b.notes || "").trim(), name = String(b.job || "").trim();
            if (b.removed) jobs.push({ job: name || b.from, from: b.from, removed: true });
            else if (text !== "" || (b.from !== "" && name !== b.from)) jobs.push({ job: name, notes: text, from: b.from });
        }
        return { salary_target: salarySpin.value, salary_currency: currencyCombo.currentText, salary_by_role: pay,
                 about_right_to_work: rightField.text.trim(), about_start: startField.text.trim(),
                 about_experience: generalField.text.trim(), about_jobs: jobs };
    }
    function changed() { return loaded !== "" && JSON.stringify(collect()) !== loaded; }
    function tryClose() {                 // the ✕ and the Esc key: ask once before throwing changes away
        if (changed() && !confirmClose) {
            confirmClose = true;
            err = "You changed About you and did not save. Press Save, or close once more to discard the changes.";
            return;
        }
        close();
    }
    // a job's name as it is typed: empty or at its limit is said at once, naming the job (WorkNotes.name_problem)
    function jobNameSaid(text, from) {
        var said = bridge.jobNameProblem(text, from || "", true);
        if (said !== "") aboutBlame.say(said, "job");
        else if (aboutBlame.box === "job") aboutBlame.say("", "");    // only its own words go: another fault stays said
    }
    // Remove on a job box: a job with notes asks once (its notes would go); a job the CV names stays listed as removed
    property int removeAsked: -1
    function removeBox(i) {
        var b = boxModel.get(i);
        if (String(b.notes || "").trim() !== "" && removeAsked !== i) {
            removeAsked = i;
            err = "“" + b.job + "” has notes. Press Remove once more to drop the job and its notes.";
            return;
        }
        removeAsked = -1; err = "";
        if (b.earlier) boxModel.remove(i);
        else { boxModel.setProperty(i, "removed", true); boxModel.setProperty(i, "notes", ""); }
        notesTick++;
    }
    function payRoles(upTo) { var out = []; for (var i = 0; i < upTo; i++) out.push(payModel.get(i).role); return out; }
    function payLines() { var out = []; for (var i = 0; i < payModel.count; i++) out.push({ role: payModel.get(i).role.trim(), amount: payModel.get(i).amount }); return out; }
    // the figures for kinds of role are saved on their own, next to them: Change and a new figure need no hunt for Save below
    property string savedPay: "[]"        // the lines as last saved
    property string payNote: ""           // what their own Save said
    readonly property bool payChanged: { payTick; return JSON.stringify(payLines()) !== savedPay; }
    function savePay() {
        for (var i = 0; i < payModel.count; i++) {
            var line = bridge.payProblem(payModel.get(i).role.trim(), payModel.get(i).amount, payRoles(i));
            if (line !== "") { payNote = ""; payBox = ""; payErr = "“" + payModel.get(i).role + "”: " + line; return; }
        }
        var saved = bridge.saveAboutYou({ salary_by_role: payLines(), salary_currency: currencyCombo.currentText });
        if (!(saved && saved.ok)) { payNote = ""; payBox = ""; payErr = (saved && saved.msg) || "The figures could not be saved."; return; }
        payErr = ""; payBox = ""; savedPay = JSON.stringify(payLines()); payNote = "✓ Saved. Forms now give these figures for these kinds of role.";
        if (loaded !== "") { var snap = JSON.parse(loaded); snap.salary_by_role = payLines(); snap.salary_currency = currencyCombo.currentText; loaded = JSON.stringify(snap); }
        win.optsData = bridge.options();
    }
    property int payTick: 0               // goes up with every change of the list, so the estimate rows follow edits too
    property string estimateErr: ""       // why Change was refused, said next to the estimates
    Connections { target: payModel
        function onDataChanged() { aboutDialog.payTick++; aboutDialog.payNote = ""; }
        function onCountChanged() { aboutDialog.payTick++; aboutDialog.estimateErr = ""; aboutDialog.payNote = ""; } }
    function hasPay(role) {               // a figure of your own is already given for this kind of role (OptionsService.pay_key)
        var key = bridge.payKey(role);
        for (var i = 0; i < payModel.count; i++) if (bridge.payKey(payModel.get(i).role) === key) return true;
        return false;
    }
    function changeEstimate(role, estimateCzk) {   // an estimate becomes a figure of your own, ready to change: by the same rule as Add
        var amount = bridge.ownFigure(estimateCzk, currencyCombo.currentText);     // in the currency you chose, not always crowns
        estimateErr = bridge.payProblem(String(role), amount, payRoles(payModel.count));
        if (estimateErr === "") payModel.append({ role: String(role), amount: amount });
    }
    function addPay() {                   // the back end's rule for one line (OptionsService.pay_problem), with its words
        var role = payRole.text.trim();
        var fault = bridge.payFault(role, payAmount.value, payRoles(payModel.count));      // the back end says which box
        payErr = fault.msg; payBox = fault.box;
        payAmount.flagged = payBox === "amount";
        if (payErr !== "") return;
        payModel.append({ role: role, amount: payAmount.value });
        payRole.text = ""; payAmount.value = 0;
        if (err !== "" && problem().text === "") err = "";      // the "typed but not added" line goes once it is added
    }
    // what must be put right before saving, in the window's own words, and the box it is about ("" when all is well).
    // Only the one-line boxes are named; a fault in the notes, or in their size together, is the red line alone.
    function problem() {
        function fault(text, box) { return { text: text, box: box || "" }; }
        if (payRole.text.trim() !== "") return fault("“" + payRole.text.trim().substring(0, 40) + "” is typed under “A different figure for” but not added. Press Add, or empty the box.");
        for (var i = 0; i < payModel.count; i++) {      // each line by the same rule as Add
            var line = bridge.payProblem(payModel.get(i).role.trim(), payModel.get(i).amount, payRoles(i));
            if (line !== "") return fault("A line under “A different figure for” needs a change: its red line says why.");
        }
        if (win.hasNonLatin(rightField.text) || win.hasNonLatin(startField.text))        // each box in other letters turns red
            return fault("Write the right to work and the start in English (Latin letters): they go into English letters and forms.", "latin");
        var jobs = collect().about_jobs;                 // each job that is saved, by the back end's rule for its name
        for (var k = 0; k < jobs.length; k++) {
            var named = jobs[k].removed ? "" : bridge.jobNameProblem(jobs[k].job, jobs[k].from || "", false);
            if (named !== "") return fault(named, "job");
        }
        if (notesSize > notesMax) return fault("The notes about your work are too long together: the count under them says by how much. Shorten some, then save.");   // the number is said once, there
        if (win.hasNonLatin(generalField.text)) return fault("Write the notes about your work in English (Latin letters): they are used for English interviews and forms.");
        for (var j = 0; j < boxModel.count; j++) if (win.hasNonLatin(boxModel.get(j).notes))
            return fault("Write the note on “" + boxModel.get(j).job + "” in English (Latin letters).");
        return fault("");
    }
    // a number box holding a number outside its range: Save would change it as the window closes, unseen (as Options)
    function numberProblem() {
        var boxes = [[salarySpin, "Salary you ask for"], [payAmount, "A different figure for"]];     // the labels of their rows
        for (var i = 0; i < boxes.length; i++) {
            var box = boxes[i][0], typed = box.typed();
            box.flagged = !isNaN(typed) && (typed < box.from || typed > box.to);
            if (box.flagged) { box.note = ""; return "“" + boxes[i][1] + "” takes " + box.from + " to " + box.to + "; you typed " + typed + ". Change it, then save."; }
        }
        return "";
    }
    function save() {
        var wrongNumber = numberProblem();    // before the boxes are finished: they would change it unseen
        numberFault = wrongNumber !== "";
        if (wrongNumber !== "") { aboutBlame.say(wrongNumber, ""); return; }
        aboutSink.forceActiveFocus();     // finish any field that is still being edited
        err = ""; confirmClose = false;
        var p = problem();
        problemSaid = p.text !== "";
        if (p.text !== "") { aboutBlame.say(p.text, p.box); return; }
        var saved = bridge.saveAboutYou(collect());
        if (!(saved && saved.ok)) { err = (saved && saved.msg) || "About you could not be saved."; return; }
        win.optsData = bridge.options();
        ticker.text = "✓ About you saved.";
        close();
    }
    function money(n) { return Number(n).toLocaleString(Qt.locale("en_US"), "f", 0).replace(/,/g, " "); }

    background: Rectangle {
        radius: 16; color: theme.winbg; border.color: theme.line; border.width: 1
        FocusCatcher {}
    }
    Item { id: aboutSink }
    contentItem: ColumnLayout {
        spacing: 0
        DialogHeader {
            ColumnLayout { Layout.fillWidth: true; spacing: 2
                DialogTitle { text: "About you" }
                PlainText { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: theme.faint; font.pixelSize: 11
                    text: "The only facts about you the app states besides your CV: in letters, form answers and interview preparation." } }
            CloseButton { Layout.alignment: Qt.AlignTop; onClicked: aboutDialog.tryClose() } }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: theme.line }

        ScrollView {
            id: aboutScroll; objectName: "aboutScroll"
            Layout.fillWidth: true; Layout.fillHeight: true
            contentWidth: availableWidth; clip: true
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            Item {
                width: aboutDialog.width
                implicitHeight: aboutCol.implicitHeight
                FocusCatcher {}
            ColumnLayout {
                id: aboutCol
                anchors.top: parent.top; anchors.left: parent.left; anchors.right: parent.right
                spacing: 16
                Item { Layout.preferredHeight: 2 }

                // ── SALARY ──
                ColumnLayout { Layout.fillWidth: true; Layout.leftMargin: 16; Layout.rightMargin: 16; spacing: 6
                    GroupTitle { text: "Salary" }
                    PlainText { objectName: "usesSalary"; Layout.fillWidth: true; wrapMode: Text.WordWrap; color: theme.faint; font.pixelSize: 11
                        text: (aboutDialog.info.uses || {}).salary || "" }
                    Card {
                        SRow { label: "Salary you ask for"; hint: "gross per month · 0 = none given"
                            RowLayout { spacing: 8
                                ThemedSpin { id: salarySpin; objectName: "salarySpin"; from: 0; to: win.limits.salary_max; stepSize: 1000; value: 0
                                    onEdited: aboutDialog.recheckNumbers() }
                                ThemedCombo { id: currencyCombo; objectName: "currencyCombo"; implicitWidth: 84; plainText: true } } }
                        // with 0: what forms give instead, the app's own estimate for your kinds of role (or why there is none)
                        ColumnLayout { objectName: "salaryEstimates"; Layout.fillWidth: true; Layout.leftMargin: 14; Layout.rightMargin: 12
                            Layout.bottomMargin: 10; spacing: 4
                            PlainText { objectName: "salaryNote"; Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 11; color: theme.faint
                                text: salarySpin.value > 0
                                      ? "Form answers give this as your expectation, and Insights compares what postings pay with it."
                                      : ((aboutDialog.info.estimates || {}).note || "") }
                            Repeater { model: salarySpin.value > 0 ? [] : ((aboutDialog.info.estimates || {}).rows || [])
                                RowLayout { Layout.fillWidth: true; spacing: 8
                                    readonly property bool yours: aboutDialog.payTick >= 0 && aboutDialog.hasPay(modelData.role)   // follows every edit
                                    PlainText { text: modelData.role; color: theme.soft; font.pixelSize: 12; Layout.fillWidth: true; wrapMode: Text.Wrap }
                                    PlainText { objectName: "estimate_" + index; text: parent.yours ? "your figure below" : "about " + modelData.text
                                        color: parent.yours ? theme.faint : theme.ink; font.pixelSize: 12; font.bold: !parent.yours }
                                    SmallButton { objectName: "estimateChange_" + index; visible: !parent.yours; text: "Change"
                                        onClicked: aboutDialog.changeEstimate(modelData.role, modelData.amount) } } }
                            PlainText { objectName: "estimateErr"; visible: salarySpin.value === 0 && aboutDialog.estimateErr !== ""; Layout.fillWidth: true; wrapMode: Text.WordWrap
                                color: theme.crit; font.pixelSize: 11; font.bold: true; text: aboutDialog.estimateErr }
                        }
                        Sep {}
                        SRow { label: "A different figure for"; hint: "a kind of role, as in job titles · used instead of the one above"
                            RowLayout { spacing: 6
                                TextField { id: payRole; objectName: "payRole"; implicitWidth: 120; implicitHeight: 30; maximumLength: win.limits.pay_role
                                    placeholderText: "e.g. support"; placeholderTextColor: theme.faint; color: theme.ink; font.pixelSize: 12; selectByMouse: true
                                    background: Rectangle { radius: 8; color: theme.surface; border.width: 1
                                        border.color: aboutDialog.payBox === "role" ? theme.crit : (payRole.activeFocus ? theme.accent : theme.line) }
                                    onTextEdited: { aboutDialog.payErr = ""; aboutDialog.payBox = ""; payAmount.flagged = false; }
                                    onAccepted: aboutDialog.addPay() }
                                ThemedSpin { id: payAmount; objectName: "payAmount"; from: 0; to: win.limits.salary_max; stepSize: 1000; value: 0
                                    onEdited: { if (aboutDialog.payBox === "amount") { aboutDialog.payErr = ""; aboutDialog.payBox = ""; } aboutDialog.recheckNumbers(); } }
                                SmallButton { objectName: "payAdd"; text: "+ Add"; onClicked: aboutDialog.addPay() } } }
                        PlainText { objectName: "payErr"; visible: aboutDialog.payErr !== ""; Layout.fillWidth: true; Layout.leftMargin: 14; Layout.rightMargin: 12
                            wrapMode: Text.WordWrap; color: theme.crit; font.pixelSize: 11; font.bold: true; text: aboutDialog.payErr }
                        AtLimit { id: payRoleFull; objectName: "payRoleFull"; field: payRole; name: "A kind of role"
                            Layout.fillWidth: true; Layout.leftMargin: 14; Layout.rightMargin: 12 }
                        // the figures you gave: each can be changed where it stands, or removed
                        ColumnLayout { objectName: "payRows"; visible: payModel.count > 0; Layout.fillWidth: true; Layout.leftMargin: 14
                            Layout.rightMargin: 12; Layout.bottomMargin: 10; spacing: 6
                            Repeater { model: payModel
                                RowLayout { Layout.fillWidth: true; spacing: 6
                                    TextField { id: payRowRole; objectName: "payRowRole_" + index; Layout.fillWidth: true; implicitHeight: 30; text: model.role
                                        maximumLength: win.limits.pay_role; color: theme.ink; font.pixelSize: 12; selectByMouse: true
                                        // a line the back end refuses is red where it stands, with its reason under it (payTick: any line's change)
                                        readonly property string fault: { aboutDialog.payTick; return model.role === undefined ? ""
                                            : bridge.payProblem(String(model.role).trim(), model.amount, aboutDialog.payRoles(index)); }
                                        readonly property bool wrong: fault !== ""
                                        background: Rectangle { radius: 8; color: theme.surface; border.width: 1
                                            border.color: payRowRole.wrong ? theme.crit : (payRowRole.activeFocus ? theme.accent : theme.line) }
                                        onTextEdited: payModel.setProperty(index, "role", text) }
                                    ThemedSpin { objectName: "payRowAmount_" + index; from: 0; to: win.limits.salary_max; stepSize: 1000; value: model.amount
                                        onValueChanged: if (value !== model.amount) payModel.setProperty(index, "amount", value) }
                                    PlainText { text: currencyCombo.currentText; color: theme.faint; font.pixelSize: 11 }
                                    SmallButton { objectName: "payRowRemove_" + index; text: "Remove"; onClicked: payModel.remove(index) } } }
                            RowLayout { Layout.fillWidth: true; spacing: 8
                                PlainText { objectName: "payNote"; Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 11
                                    color: aboutDialog.payNote !== "" ? theme.good : theme.faint
                                    text: aboutDialog.payNote !== "" ? aboutDialog.payNote
                                          : (aboutDialog.payChanged ? "Not saved yet: save these figures here, or with Save below." : "") }
                                PillButton { objectName: "paySave"; visible: aboutDialog.payChanged; primaryStyle: true; text: "Save figures"
                                    onClicked: aboutDialog.savePay() } }
                            Repeater { model: payModel      // each refused line says why, under the list
                                PlainText { objectName: "payRowErr_" + index; Layout.fillWidth: true; wrapMode: Text.WordWrap; color: theme.crit
                                    font.pixelSize: 11; font.bold: true; text: { aboutDialog.payTick; var f = model.role === undefined ? ""
                                        : bridge.payProblem(String(model.role).trim(), model.amount, aboutDialog.payRoles(index));
                                        return f === "" ? "" : "“" + model.role + "”: " + f; } visible: text !== "" } }
                        }
                    }
                }

                // ── RIGHT TO WORK AND START ──
                ColumnLayout { Layout.fillWidth: true; Layout.leftMargin: 16; Layout.rightMargin: 16; spacing: 6
                    GroupTitle { text: "Right to work and start" }
                    Card {
                        ColumnLayout { Layout.fillWidth: true; Layout.leftMargin: 14; Layout.rightMargin: 14; Layout.topMargin: 10; Layout.bottomMargin: 10; spacing: 6
                            PlainText { text: "Right to work"; color: theme.ink; font.pixelSize: 13 }
                            PlainText { objectName: "usesRight"; Layout.fillWidth: true; wrapMode: Text.WordWrap; color: theme.faint; font.pixelSize: 11
                                text: ((aboutDialog.info.uses || {}).right || "") + " Choose a usual answer, then change it if you need to." }
                            Flow { objectName: "rightChoices"; Layout.fillWidth: true; spacing: 6
                                Repeater { model: aboutDialog.info.right_choices || []
                                    Rectangle { objectName: "rightChoice_" + index; radius: 999; implicitHeight: 26; implicitWidth: choiceText.implicitWidth + 20
                                        color: rightField.text === modelData ? theme.accent : (choiceMa.containsMouse ? theme.surface2 : theme.inset)
                                        border.width: 1; border.color: rightField.text === modelData ? theme.accent : theme.line
                                        PlainText { id: choiceText; anchors.centerIn: parent; text: modelData; font.pixelSize: 11
                                            color: rightField.text === modelData ? theme.accentInk : theme.ink }
                                        MouseArea { id: choiceMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                            onClicked: { rightField.text = modelData; aboutDialog.err = ""; } } } } }
                            TextField { id: rightField; objectName: "rightField"; Layout.fillWidth: true; implicitHeight: 30
                                placeholderText: "e.g. EU citizen, no permit needed"; placeholderTextColor: theme.faint
                                color: theme.ink; font.pixelSize: 12; selectByMouse: true; maximumLength: win.limits.options.about_right_to_work
                                onTextEdited: aboutBlame.say(text.length >= maximumLength ? "“Right to work” takes up to " + maximumLength + " characters." : "", "right")
                                background: Rectangle { radius: 8; color: theme.surface; border.width: 1
                                    border.color: rightField.wrong ? theme.crit : (rightField.activeFocus ? theme.accent : theme.line) }
                                readonly property bool wrong: aboutBlame.box === "right" || (aboutBlame.box === "latin" && win.hasNonLatin(text)) }
                        }
                        Sep {}
                        ColumnLayout { Layout.fillWidth: true; Layout.leftMargin: 14; Layout.rightMargin: 14; Layout.topMargin: 10; Layout.bottomMargin: 10; spacing: 6
                            PlainText { text: "You can start"; color: theme.ink; font.pixelSize: 13 }
                            PlainText { objectName: "usesStart"; Layout.fillWidth: true; wrapMode: Text.WordWrap; color: theme.faint; font.pixelSize: 11
                                text: (aboutDialog.info.date_example ? "A date (" + aboutDialog.info.date_example + ")" : "A date") + " or a time from now (two weeks, one month). " + ((aboutDialog.info.uses || {}).start || "") }
                            TextField { id: startField; objectName: "startField"; Layout.fillWidth: true; implicitHeight: 30
                                placeholderText: "e.g. within two weeks"; placeholderTextColor: theme.faint
                                color: theme.ink; font.pixelSize: 12; selectByMouse: true; maximumLength: win.limits.options.about_start
                                onTextEdited: {
                                    aboutBlame.say(text.length >= maximumLength ? "“You can start” takes up to " + maximumLength + " characters." : "", "start");
                                    aboutDialog.start = bridge.startPreview(text);
                                }
                                background: Rectangle { radius: 8; color: theme.surface; border.width: 1
                                    border.color: aboutDialog.start.ok === false || startField.wrong ? theme.crit : (startField.activeFocus ? theme.accent : theme.line) }
                                readonly property bool wrong: aboutBlame.box === "start" || (aboutBlame.box === "latin" && win.hasNonLatin(text)) }
                            PlainText { objectName: "startPreview"; visible: (aboutDialog.start.text || "") !== ""; Layout.fillWidth: true; wrapMode: Text.WordWrap
                                font.pixelSize: 11; font.bold: aboutDialog.start.ok === false
                                color: aboutDialog.start.ok === false ? theme.crit : theme.good; text: aboutDialog.start.text || "" }
                        }
                    }
                }

                // ── YOUR WORK ──
                ColumnLayout { Layout.fillWidth: true; Layout.leftMargin: 16; Layout.rightMargin: 16; spacing: 6
                    GroupTitle { text: "More about your work" }
                    PlainText { objectName: "usesWork"; Layout.fillWidth: true; wrapMode: Text.WordWrap; color: theme.faint; font.pixelSize: 11
                        text: "What you really did in each job beyond what the CV says: tasks, tools, team, results. " + ((aboutDialog.info.uses || {}).work || "") }
                    PlainText { objectName: "jobsFrom"; Layout.fillWidth: true; wrapMode: Text.WordWrap; color: theme.faint; font.pixelSize: 11
                        visible: text !== ""
                        text: (aboutDialog.info.jobs_from_text || {})[aboutDialog.info.jobs_from || ""] || "" }
                    Card {
                        PlainText { objectName: "noJobs"; visible: boxModel.count === 0; Layout.fillWidth: true; Layout.margins: 14; wrapMode: Text.WordWrap
                            color: theme.soft; font.pixelSize: 12
                            text: "Neither your master CV nor My details names a job the app can read. Write about your work under Other work." }
                        Repeater { model: boxModel
                            ColumnLayout { Layout.fillWidth: true; Layout.leftMargin: 14; Layout.rightMargin: 14; Layout.topMargin: 10; spacing: 5
                                // a removed job: one line, and a way back
                                RowLayout { visible: model.removed; Layout.fillWidth: true; spacing: 8
                                    PlainText { objectName: "boxRemovedName_" + index; text: model.job + " · removed, no notes"; color: theme.faint; font.pixelSize: 12
                                        Layout.fillWidth: true; wrapMode: Text.Wrap }
                                    SmallButton { objectName: "boxBack_" + index; text: "Bring back"; onClicked: { boxModel.setProperty(index, "removed", false); aboutDialog.notesTick++; } } }
                                RowLayout { visible: !model.removed; Layout.fillWidth: true; spacing: 8
                                    TextField { id: boxName; objectName: "boxName_" + index; Layout.fillWidth: true; implicitHeight: 30; text: model.job
                                        maximumLength: aboutDialog.info.max_job_name; color: theme.ink; font.pixelSize: 13; font.bold: true; selectByMouse: true
                                        background: Rectangle { radius: 8; color: boxName.activeFocus ? theme.surface : "transparent"; border.width: 1
                                            border.color: boxName.text.trim() === "" ? theme.crit : (boxName.activeFocus ? theme.accent : "transparent") }
                                        onTextEdited: { boxModel.setProperty(index, "job", text); aboutDialog.removeAsked = -1; aboutDialog.notesTick++;
                                                        aboutDialog.jobNameSaid(text, model.from); } }
                                    PlainText { visible: model.earlier; text: aboutDialog.info.jobs_from === "cv" ? "no longer in your CV" : "no longer in My details"
                                        color: theme.warn; font.pixelSize: 10; font.bold: true }
                                    SmallButton { objectName: "boxRemove_" + index; text: "Remove"; onClicked: aboutDialog.removeBox(index) } }
                                Rectangle { visible: !model.removed; Layout.fillWidth: true; radius: 8; color: theme.surface; border.width: 1
                                    // in other letters, or the notes too long together: each box with a fault is red
                                    border.color: win.hasNonLatin(boxEdit.text) || (aboutDialog.notesSize > aboutDialog.notesMax && boxEdit.text !== "") ? theme.crit
                                                  : (boxEdit.activeFocus ? theme.accent : theme.line)
                                    implicitHeight: Math.max(70, boxEdit.implicitHeight + 16)
                                    BoxEdit { id: boxEdit; objectName: "boxNotes_" + index
                                        color: theme.ink; font.pixelSize: 12; selectionColor: theme.accent; text: model.notes
                                        onTextChanged: if (text !== model.notes) { boxModel.setProperty(index, "notes", text); aboutDialog.err = ""; aboutDialog.removeAsked = -1; aboutDialog.notesTick++; }
                                        PlainText { visible: boxEdit.text === ""; width: parent.width; wrapMode: Text.WordWrap; color: theme.faint; font.pixelSize: 12
                                            text: "e.g. I was in a team of four. I wrote the import service in Python, added its tests, and fixed about thirty tickets." } } }
                            } }
                        ColumnLayout { Layout.fillWidth: true; Layout.leftMargin: 14; Layout.rightMargin: 14; Layout.topMargin: 10; Layout.bottomMargin: 10; spacing: 5
                            PlainText { text: "Other work"; color: theme.ink; font.pixelSize: 13; font.bold: true }
                            PlainText { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: theme.faint; font.pixelSize: 11
                                text: "Projects, volunteering, anything that belongs to no job above." }
                            Rectangle { Layout.fillWidth: true; radius: 8; color: theme.surface; border.width: 1
                                // the notes over their size together: the box turns red with the count under it
                                border.color: aboutDialog.notesSize > aboutDialog.notesMax || win.hasNonLatin(generalField.text) ? theme.crit
                                              : (generalField.activeFocus ? theme.accent : theme.line)
                                implicitHeight: Math.max(70, generalField.implicitHeight + 16)
                                BoxEdit { id: generalField; objectName: "generalField"
                                    color: theme.ink; font.pixelSize: 12; selectionColor: theme.accent
                                    onTextChanged: { if (activeFocus) aboutDialog.err = ""; aboutDialog.notesTick++; } } }
                            PlainText { objectName: "notesCount"; Layout.fillWidth: true; horizontalAlignment: Text.AlignRight; font.pixelSize: 11
                                color: aboutDialog.notesSize > aboutDialog.notesMax ? theme.crit : theme.faint
                                font.bold: aboutDialog.notesSize > aboutDialog.notesMax
                                text: aboutDialog.notesSize > aboutDialog.notesMax
                                      ? (aboutDialog.notesSize - aboutDialog.notesMax) + " characters too long together (the limit is " + aboutDialog.notesMax + ")"
                                      : aboutDialog.notesSize + " of " + aboutDialog.notesMax + " characters, all notes together" }
                        }
                    }
                }

                // ── YOUR OWN LETTERS ──
                ColumnLayout { Layout.fillWidth: true; Layout.leftMargin: 16; Layout.rightMargin: 16; spacing: 6
                    GroupTitle { text: "Your own letters" }
                    Card {
                        SRow { label: "Letters you wrote yourself"
                            hint: (aboutDialog.myLetters.count || 0) + " in the " + (aboutDialog.myLetters.name || "my_letters")
                                  + " folder · never changed by the app"
                            SmallButton { objectName: "myLettersOpen"; text: "Open folder"
                                onClicked: { var r = bridge.openMyLetters();
                                    ticker.text = (r && r.ok) ? "Put letters you wrote yourself there, named like Name_CoverLetter_Company.docx."
                                                              : ((r && r.msg) || "Couldn't open the folder."); } } }
                    }
                }
                Item { Layout.preferredHeight: 4 }
            }
            }
        }

        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: theme.line }
        DialogFooter {
            PlainText { objectName: "aboutErr"; Layout.fillWidth: true; visible: aboutDialog.err !== ""; wrapMode: Text.WordWrap
                color: theme.crit; font.pixelSize: 12; font.bold: true; text: aboutDialog.err }
            Item { Layout.fillWidth: aboutDialog.err === "" }
            SmallButton { id: aboutCancelBtn; objectName: "aboutCancel"; text: aboutDialog.confirmClose ? "Discard changes" : "Cancel"; onClicked: aboutDialog.tryClose() }
            PillButton { id: aboutSaveBtn; objectName: "aboutSave"; primaryStyle: true; text: "Save"; onClicked: aboutDialog.save() }
        }
    }
}
