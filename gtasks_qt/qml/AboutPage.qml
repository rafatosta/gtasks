import QtQuick
import org.kde.kirigamiaddons.formcard as FormCard

/// The Kirigami About page, with the same details as the GNOME About dialog.
FormCard.AboutPage {
    objectName: "aboutPage"
    aboutData: ({
        displayName: "GTasks",
        productName: "gtasks",
        componentName: "gtasks",
        programIconName: backend.appId,
        programLogo: "",
        desktopFileName: backend.appId,
        version: backend.version,
        shortDescription: backend.text("A task manager for GNOME with local lists and Google Tasks."),
        homepage: "https://github.com/rafatosta/gtasks",
        bugAddress: "https://github.com/rafatosta/gtasks/issues",
        copyrightStatement: "© 2026 Rafael Tosta",
        otherText: "",
        authors: [{ name: "Rafael Tosta", task: "", emailAddress: "", webAddress: "https://github.com/rafatosta", ocsUsername: "" }],
        credits: [],
        translators: [],
        licenses: [{
            name: "GNU General Public License v3.0 or later",
            text: "GTasks is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version.\n\nhttps://www.gnu.org/licenses/gpl-3.0.html",
            spdx: "GPL-3.0-or-later"
        }]
    })
}
