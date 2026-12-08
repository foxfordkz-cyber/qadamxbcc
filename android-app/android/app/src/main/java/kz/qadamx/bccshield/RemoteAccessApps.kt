package kz.qadamx.bccshield

/**
 * Remote-control apps scammers ask victims to install, mapped to the codes the transfer
 * context accepts (TransferContextIn.remote_access_apps). Pure Kotlin so it is unit-tested
 * without a device. Each package is also declared in AndroidManifest <queries>.
 */
object RemoteAccessApps {
    val PACKAGES: Map<String, String> = linkedMapOf(
        "com.anydesk.anydeskandroid" to "anydesk",
        "com.rustdesk.rustdesk" to "rustdesk",
        "com.teamviewer.teamviewer.market" to "teamviewer",
        "com.teamviewer.quicksupport.market" to "quicksupport",
    )

    /** Codes of the installed apps, in a stable order, without duplicates. */
    fun detect(isInstalled: (String) -> Boolean): List<String> =
        PACKAGES.entries
            .filter { (pkg, _) -> runCatching { isInstalled(pkg) }.getOrDefault(false) }
            .map { it.value }
            .distinct()
}
