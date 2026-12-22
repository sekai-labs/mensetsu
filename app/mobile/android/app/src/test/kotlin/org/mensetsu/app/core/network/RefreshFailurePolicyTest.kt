package org.mensetsu.app.core.network

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.mensetsu.contracts.infrastructure.ClientException
import org.mensetsu.contracts.infrastructure.ServerException
import java.io.IOException

class RefreshFailurePolicyTest {

    @Test
    fun `rejected refresh token clears the session`() {
        assertTrue(shouldClearSessionOnRefreshFailure(ClientException(statusCode = 401)))
        assertTrue(shouldClearSessionOnRefreshFailure(ClientException(statusCode = 403)))
        assertTrue(shouldClearSessionOnRefreshFailure(ClientException(statusCode = 400)))
    }

    @Test
    fun `transient network failure preserves the refresh token`() {
        assertFalse(shouldClearSessionOnRefreshFailure(IOException("connection reset")))
        assertFalse(shouldClearSessionOnRefreshFailure(ServerException(statusCode = 503)))
        assertFalse(shouldClearSessionOnRefreshFailure(ClientException(statusCode = 429)))
    }
}
