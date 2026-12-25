from google.protobuf.internal import containers as _containers
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Iterable as _Iterable, Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class ListProvidersRequest(_message.Message):
    __slots__ = ("llm_config_json",)
    LLM_CONFIG_JSON_FIELD_NUMBER: _ClassVar[int]
    llm_config_json: str
    def __init__(self, llm_config_json: _Optional[str] = ...) -> None: ...

class ProviderSummary(_message.Message):
    __slots__ = ("provider_key", "name", "has_key", "base_url", "default_models", "default_model")
    PROVIDER_KEY_FIELD_NUMBER: _ClassVar[int]
    NAME_FIELD_NUMBER: _ClassVar[int]
    HAS_KEY_FIELD_NUMBER: _ClassVar[int]
    BASE_URL_FIELD_NUMBER: _ClassVar[int]
    DEFAULT_MODELS_FIELD_NUMBER: _ClassVar[int]
    DEFAULT_MODEL_FIELD_NUMBER: _ClassVar[int]
    provider_key: str
    name: str
    has_key: bool
    base_url: str
    default_models: _containers.RepeatedScalarFieldContainer[str]
    default_model: str
    def __init__(self, provider_key: _Optional[str] = ..., name: _Optional[str] = ..., has_key: _Optional[bool] = ..., base_url: _Optional[str] = ..., default_models: _Optional[_Iterable[str]] = ..., default_model: _Optional[str] = ...) -> None: ...

class ListProvidersResponse(_message.Message):
    __slots__ = ("providers",)
    PROVIDERS_FIELD_NUMBER: _ClassVar[int]
    providers: _containers.RepeatedCompositeFieldContainer[ProviderSummary]
    def __init__(self, providers: _Optional[_Iterable[_Union[ProviderSummary, _Mapping]]] = ...) -> None: ...

class ListProviderModelsRequest(_message.Message):
    __slots__ = ("provider_key", "llm_config_json")
    PROVIDER_KEY_FIELD_NUMBER: _ClassVar[int]
    LLM_CONFIG_JSON_FIELD_NUMBER: _ClassVar[int]
    provider_key: str
    llm_config_json: str
    def __init__(self, provider_key: _Optional[str] = ..., llm_config_json: _Optional[str] = ...) -> None: ...

class ModelSummary(_message.Message):
    __slots__ = ("id", "name", "owned_by")
    ID_FIELD_NUMBER: _ClassVar[int]
    NAME_FIELD_NUMBER: _ClassVar[int]
    OWNED_BY_FIELD_NUMBER: _ClassVar[int]
    id: str
    name: str
    owned_by: str
    def __init__(self, id: _Optional[str] = ..., name: _Optional[str] = ..., owned_by: _Optional[str] = ...) -> None: ...

class ListProviderModelsResponse(_message.Message):
    __slots__ = ("provider_key", "models", "source")
    PROVIDER_KEY_FIELD_NUMBER: _ClassVar[int]
    MODELS_FIELD_NUMBER: _ClassVar[int]
    SOURCE_FIELD_NUMBER: _ClassVar[int]
    provider_key: str
    models: _containers.RepeatedCompositeFieldContainer[ModelSummary]
    source: str
    def __init__(self, provider_key: _Optional[str] = ..., models: _Optional[_Iterable[_Union[ModelSummary, _Mapping]]] = ..., source: _Optional[str] = ...) -> None: ...

class TutorWorkspaceChatRequest(_message.Message):
    __slots__ = ("workspace_id", "message", "history_json", "lesson_id", "session_title", "section_context", "llm_config_json", "provider_key", "model", "mode")
    WORKSPACE_ID_FIELD_NUMBER: _ClassVar[int]
    MESSAGE_FIELD_NUMBER: _ClassVar[int]
    HISTORY_JSON_FIELD_NUMBER: _ClassVar[int]
    LESSON_ID_FIELD_NUMBER: _ClassVar[int]
    SESSION_TITLE_FIELD_NUMBER: _ClassVar[int]
    SECTION_CONTEXT_FIELD_NUMBER: _ClassVar[int]
    LLM_CONFIG_JSON_FIELD_NUMBER: _ClassVar[int]
    PROVIDER_KEY_FIELD_NUMBER: _ClassVar[int]
    MODEL_FIELD_NUMBER: _ClassVar[int]
    MODE_FIELD_NUMBER: _ClassVar[int]
    workspace_id: str
    message: str
    history_json: str
    lesson_id: str
    session_title: str
    section_context: str
    llm_config_json: str
    provider_key: str
    model: str
    mode: str
    def __init__(self, workspace_id: _Optional[str] = ..., message: _Optional[str] = ..., history_json: _Optional[str] = ..., lesson_id: _Optional[str] = ..., session_title: _Optional[str] = ..., section_context: _Optional[str] = ..., llm_config_json: _Optional[str] = ..., provider_key: _Optional[str] = ..., model: _Optional[str] = ..., mode: _Optional[str] = ...) -> None: ...

class ChatCitation(_message.Message):
    __slots__ = ("id", "title", "snippet")
    ID_FIELD_NUMBER: _ClassVar[int]
    TITLE_FIELD_NUMBER: _ClassVar[int]
    SNIPPET_FIELD_NUMBER: _ClassVar[int]
    id: str
    title: str
    snippet: str
    def __init__(self, id: _Optional[str] = ..., title: _Optional[str] = ..., snippet: _Optional[str] = ...) -> None: ...

class ChatVideo(_message.Message):
    __slots__ = ("video_id", "title", "url", "channel", "duration")
    VIDEO_ID_FIELD_NUMBER: _ClassVar[int]
    TITLE_FIELD_NUMBER: _ClassVar[int]
    URL_FIELD_NUMBER: _ClassVar[int]
    CHANNEL_FIELD_NUMBER: _ClassVar[int]
    DURATION_FIELD_NUMBER: _ClassVar[int]
    video_id: str
    title: str
    url: str
    channel: str
    duration: str
    def __init__(self, video_id: _Optional[str] = ..., title: _Optional[str] = ..., url: _Optional[str] = ..., channel: _Optional[str] = ..., duration: _Optional[str] = ...) -> None: ...

class TutorWorkspaceChatResponse(_message.Message):
    __slots__ = ("reply", "citations", "videos", "tool_events", "provider_used", "model_used")
    REPLY_FIELD_NUMBER: _ClassVar[int]
    CITATIONS_FIELD_NUMBER: _ClassVar[int]
    VIDEOS_FIELD_NUMBER: _ClassVar[int]
    TOOL_EVENTS_FIELD_NUMBER: _ClassVar[int]
    PROVIDER_USED_FIELD_NUMBER: _ClassVar[int]
    MODEL_USED_FIELD_NUMBER: _ClassVar[int]
    reply: str
    citations: _containers.RepeatedCompositeFieldContainer[ChatCitation]
    videos: _containers.RepeatedCompositeFieldContainer[ChatVideo]
    tool_events: _containers.RepeatedScalarFieldContainer[str]
    provider_used: str
    model_used: str
    def __init__(self, reply: _Optional[str] = ..., citations: _Optional[_Iterable[_Union[ChatCitation, _Mapping]]] = ..., videos: _Optional[_Iterable[_Union[ChatVideo, _Mapping]]] = ..., tool_events: _Optional[_Iterable[str]] = ..., provider_used: _Optional[str] = ..., model_used: _Optional[str] = ...) -> None: ...
