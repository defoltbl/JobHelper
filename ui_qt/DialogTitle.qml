// DialogTitle: the name of a dialog in its header. One size and weight for every dialog; a long name wraps.
import QtQuick
import QtQuick.Layouts

PlainText {
    Layout.fillWidth: true; wrapMode: Text.Wrap
    color: theme.ink; font.pixelSize: 17; font.bold: true
}
