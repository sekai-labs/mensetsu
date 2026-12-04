package org.mensetsu.app.core.network

import org.mensetsu.contracts.infrastructure.ClientException
import org.mensetsu.contracts.infrastructure.ServerException
import java.io.IOException

/**
 * Turns transport and HTTP failures into concise, actionable copy. Raw
 * exception messages often contain base URLs or socket internals, which are
 * not useful to someone using the app.
 */
fun userFacingErrorMessage(error: Throwable): String {
    return when (error) {
        is ClientException -> when (error.statusCode) {
            401 -> "Your session has expired. Sign in again."
            403 -> "You do not have access to this item."
            404 -> "That item could not be found."
            409 -> "This item changed while you were working. Refresh and try again."
            in 400..499 -> "The request could not be completed. Check the details and try again."
            else -> "The server rejected the request. Try again."
        }
        is ServerException -> "The server had a problem. Try again in a moment."
        is IOException -> "Can't reach the server. Check your connection and try again."
        else -> error.message?.takeIf { it.isNotBlank() }
            ?: "Something went wrong. Try again."
    }
}
