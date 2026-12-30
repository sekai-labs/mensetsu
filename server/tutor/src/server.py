"""gRPC server entrypoint for mensetsu-tutor (port 50053)."""

from __future__ import annotations

import asyncio
import logging
import os

import grpc
from src.agent import run_tutor_chat
from src.grpc.v1 import tutor_pb2, tutor_pb2_grpc
from src.internal_auth import GrpcAuthInterceptor, get_internal_token
from src.providers import fetch_provider_models, list_configured_providers

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("mensetsu.tutor.server")


class TutorServicer(tutor_pb2_grpc.TutorServiceServicer):
    async def ListProviders(self, request, context):
        providers = list_configured_providers(request.llm_config_json)
        return tutor_pb2.ListProvidersResponse(
            providers=[
                tutor_pb2.ProviderSummary(
                    provider_key=p["provider_key"],
                    name=p["name"],
                    has_key=bool(p["has_key"]),
                    base_url=p["base_url"],
                    default_models=p["default_models"],
                    default_model=p.get("default_model", ""),
                )
                for p in providers
            ]
        )

    async def ListProviderModels(self, request, context):
        models, source = await fetch_provider_models(
            request.provider_key, request.llm_config_json
        )
        return tutor_pb2.ListProviderModelsResponse(
            provider_key=request.provider_key,
            models=[
                tutor_pb2.ModelSummary(
                    id=m["id"], name=m["name"], owned_by=m["owned_by"]
                )
                for m in models
            ],
            source=source,
        )

    async def WorkspaceChat(self, request, context):
        res: dict[str, object] = {}
        try:
            res = await run_tutor_chat(
                workspace_id=request.workspace_id,
                message=request.message,
                history_json=request.history_json,
                lesson_id=request.lesson_id,
                session_title=request.session_title,
                section_context=request.section_context,
                llm_config_json=request.llm_config_json,
                provider_key=request.provider_key,
                model_name=request.model,
                mode=request.mode or "lesson_tutor",
            )
            return tutor_pb2.TutorWorkspaceChatResponse(
                reply=str(res["reply"]),
                citations=[
                    tutor_pb2.ChatCitation(
                        id=str(c["id"]),
                        title=str(c["title"]),
                        snippet=str(c["snippet"]),
                    )
                    for c in res["citations"]  # type: ignore[attr-defined]
                ],
                videos=[
                    tutor_pb2.ChatVideo(
                        video_id=str(v.get("video_id", "")),
                        title=str(v.get("title", "")),
                        url=str(v.get("url", "")),
                        channel=str(v.get("channel", "")),
                        duration=str(v.get("duration", "")),
                    )
                    for v in res["videos"]  # type: ignore[attr-defined]
                ],
                tool_events=list(res["tool_events"]),  # type: ignore[arg-type]
                provider_used=str(res["provider_used"]),
                model_used=str(res["model_used"]),
            )
        except ValueError as exc:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, str(exc))
        except Exception as exc:
            logger.exception("WorkspaceChat failed")
            await context.abort(grpc.StatusCode.INTERNAL, str(exc))
        return tutor_pb2.TutorWorkspaceChatResponse()


async def serve() -> None:
    port = int(os.environ.get("TUTOR_GRPC_PORT", "50053"))
    get_internal_token()
    server = grpc.aio.server(interceptors=[GrpcAuthInterceptor()])
    tutor_pb2_grpc.add_TutorServiceServicer_to_server(TutorServicer(), server)
    bound_port = server.add_insecure_port(f"0.0.0.0:{port}")
    if bound_port == 0:
        raise RuntimeError(f"Failed to bind mensetsu-tutor gRPC to 0.0.0.0:{port}")
    logger.info("mensetsu-tutor gRPC listening on 0.0.0.0:%d", port)
    await server.start()
    await server.wait_for_termination()


if __name__ == "__main__":
    asyncio.run(serve())
