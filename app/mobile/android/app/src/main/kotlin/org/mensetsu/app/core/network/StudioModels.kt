package org.mensetsu.app.core.network

import com.squareup.moshi.Json
import com.squareup.moshi.Types
import org.mensetsu.contracts.infrastructure.Serializer

data class VideoResourceItem(
    val title: String = "",
    val url: String = ""
)

data class SessionItem(
    val id: String = "",
    @Json(name = "session_id") val sessionId: String? = null,
    val title: String = "",
    val timestamp: String = "",
    @Json(name = "focus_area") val focusArea: String? = null,
    val summary: String? = null,
    val content: String? = null,
    val completed: Boolean? = null
) {
    val stableId: String get() = id.ifBlank { sessionId.orEmpty() }
}

data class SessionDetailPayload(
    val session: SessionItem = SessionItem(),
    @Json(name = "lesson_id") val lessonId: String = "",
    @Json(name = "lesson_title") val lessonTitle: String = "",
    val skill: String? = null,
    @Json(name = "video_resources") val videoResources: List<VideoResourceItem>? = null,
    @Json(name = "video_url") val videoUrl: String? = null,
    @Json(name = "video_title") val videoTitle: String? = null,
    val position: Int = 1,
    @Json(name = "total_sessions") val totalSessions: Int = 1,
    @Json(name = "prev_session_id") val prevSessionId: String? = null,
    @Json(name = "next_session_id") val nextSessionId: String? = null
)

data class TutorProviderItem(
    @Json(name = "provider_key") val providerKey: String = "",
    val label: String = "",
    val configured: Boolean = false
)

data class KnowledgeQaCitation(
    val id: String? = null,
    val title: String? = null,
    val url: String? = null,
    val snippet: String? = null
)

data class KnowledgeQaResult(
    val answer: String = "",
    val citations: List<KnowledgeQaCitation> = emptyList()
)

data class WorkspaceRolePayload(
    @Json(name = "raw_text") val rawText: String? = null,
    val summary: String? = null,
    @Json(name = "source_url") val sourceUrl: String? = null,
    @Json(name = "company_name") val companyName: String? = null,
    @Json(name = "role_title") val roleTitle: String? = null,
    val seniority: String? = null
)

inline fun <reified T> decodeAnyPayload(raw: Any?): T? {
    if (raw == null) return null
    val json = Serializer.moshi.adapter(Any::class.java).toJson(raw)
    return Serializer.moshi.adapter(T::class.java).fromJson(json)
}

fun decodeAnyMap(raw: Any?): Map<String, Any?> {
    if (raw == null) return emptyMap()
    val json = Serializer.moshi.adapter(Any::class.java).toJson(raw)
    val type = Types.newParameterizedType(Map::class.java, String::class.java, Any::class.java)
    return Serializer.moshi.adapter<Map<String, Any?>>(type).fromJson(json).orEmpty()
}

fun decodeTutorProviders(raw: Any?): List<TutorProviderItem> {
    val map = decodeAnyMap(raw)
    val list = map["providers"] as? List<*> ?: return emptyList()
    return list.mapNotNull { item ->
        decodeAnyPayload<TutorProviderItem>(item)
    }
}

fun decodeTutorModels(raw: Any?): List<String> {
    val map = decodeAnyMap(raw)
    val list = map["models"] as? List<*> ?: return emptyList()
    return list.mapNotNull { item ->
        when (item) {
            is String -> item
            is Map<*, *> -> (item["id"] ?: item["name"] ?: item["model"])?.toString()
            else -> item?.toString()
        }
    }
}
