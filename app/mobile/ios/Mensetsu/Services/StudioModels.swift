import Foundation
import AnyCodable
import MensetsuContracts

public struct VideoResourceItem: Codable, Identifiable {
    public var id: String { url.isEmpty ? title : url }
    public let title: String
    public let url: String

    public init(title: String = "", url: String = "") {
        self.title = title
        self.url = url
    }
}

public struct SessionItem: Codable, Identifiable {
    public let id: String
    public let sessionId: String?
    public let title: String
    public let timestamp: String
    public let focusArea: String?
    public let summary: String?
    public let content: String?
    public let completed: Bool?

    public var stableId: String { id.isEmpty ? (sessionId ?? "") : id }

    enum CodingKeys: String, CodingKey {
        case id
        case sessionId = "session_id"
        case title
        case timestamp
        case focusArea = "focus_area"
        case summary
        case content
        case completed
    }
}

public struct SessionDetailPayload: Codable {
    public let session: SessionItem
    public let lessonId: String
    public let lessonTitle: String
    public let skill: String?
    public let videoResources: [VideoResourceItem]?
    public let videoUrl: String?
    public let videoTitle: String?
    public let position: Int
    public let totalSessions: Int
    public let prevSessionId: String?
    public let nextSessionId: String?

    enum CodingKeys: String, CodingKey {
        case session
        case lessonId = "lesson_id"
        case lessonTitle = "lesson_title"
        case skill
        case videoResources = "video_resources"
        case videoUrl = "video_url"
        case videoTitle = "video_title"
        case position
        case totalSessions = "total_sessions"
        case prevSessionId = "prev_session_id"
        case nextSessionId = "next_session_id"
    }
}

public struct TutorProviderItem: Codable, Identifiable {
    public var id: String { providerKey }
    public let providerKey: String
    public let label: String
    public let configured: Bool

    enum CodingKeys: String, CodingKey {
        case providerKey = "provider_key"
        case label
        case configured
    }
}

public struct KnowledgeQaCitation: Codable, Identifiable {
    public var id: String { rawId ?? url ?? title ?? UUID().uuidString }
    public let rawId: String?
    public let title: String?
    public let url: String?
    public let snippet: String?

    enum CodingKeys: String, CodingKey {
        case rawId = "id"
        case title
        case url
        case snippet
    }
}

public struct KnowledgeQaResult: Codable {
    public let answer: String
    public let citations: [KnowledgeQaCitation]

    public init(answer: String = "", citations: [KnowledgeQaCitation] = []) {
        self.answer = answer
        self.citations = citations
    }
}

public struct WorkspaceRolePayload: Codable {
    public let rawText: String?
    public let summary: String?
    public let sourceUrl: String?
    public let companyName: String?
    public let roleTitle: String?
    public let seniority: String?

    enum CodingKeys: String, CodingKey {
        case rawText = "raw_text"
        case summary
        case sourceUrl = "source_url"
        case companyName = "company_name"
        case roleTitle = "role_title"
        case seniority
    }
}

public enum StudioJSON {
    public static func decode<T: Decodable>(_ type: T.Type, from anyCodable: AnyCodable?) throws -> T {
        guard let value = anyCodable?.value, !(value is NSNull) else {
            throw APIError.invalidResponse
        }
        let data = try JSONSerialization.data(withJSONObject: value)
        return try JSONDecoder().decode(type, from: data)
    }

    public static func decodeDict(from anyCodable: AnyCodable?) -> [String: Any] {
        (anyCodable?.value as? [String: Any]) ?? [:]
    }
}
