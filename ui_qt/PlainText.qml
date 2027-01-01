// PlainText: a text shown exactly as it is written. Every text of the window is one, so the words of a posting, a mail or
// Claude are never read as formatting: a Text with no format draws an <img> and asks its server for the picture, which tells
// the sender that it was opened. Formatted text is a Text with StyledText, and each word from outside in it is escaped.
// Qt itself draws the placeholderText of a field and formats it: never put words from outside in one.
import QtQuick

Text { textFormat: Text.PlainText }
