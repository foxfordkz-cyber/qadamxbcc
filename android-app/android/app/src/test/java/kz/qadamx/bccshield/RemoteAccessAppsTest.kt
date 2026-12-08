package kz.qadamx.bccshield

import org.junit.Assert.assertEquals
import org.junit.Test

class RemoteAccessAppsTest {
    @Test
    fun reportsOnlyInstalledRemoteControlAppsAsTransferCodes() {
        val installed = setOf("com.rustdesk.rustdesk", "com.teamviewer.quicksupport.market", "org.example.other")
        assertEquals(listOf("rustdesk", "quicksupport"), RemoteAccessApps.detect { it in installed })
    }

    @Test
    fun reportsNothingWhenNoneIsInstalledOrLookupFails() {
        assertEquals(emptyList<String>(), RemoteAccessApps.detect { false })
        assertEquals(emptyList<String>(), RemoteAccessApps.detect { throw SecurityException("hidden") })
    }

    @Test
    fun everyCodeIsOneTheServerAccepts() {
        val accepted = setOf("anydesk", "rustdesk", "teamviewer", "quicksupport")
        assertEquals(accepted, RemoteAccessApps.PACKAGES.values.toSet())
        assertEquals(4, RemoteAccessApps.PACKAGES.size)
    }
}
