from __future__ import annotations

import json

from app.data.cache import NullCache
from app.data.repository import NODE_BY_ID, build_demo_profile, iter_seed_resources
from app.models import (
    DEFAULT_THEME_ID,
    THEME_BY_ID,
    ContentUploadRequest,
    ExercisePack,
    IngestionJob,
    KnowledgeNodeId,
    LearnerProfile,
    LearnerSnapshot,
    MasteryProgress,
    RecommendationBundle,
    ResourceChunk,
    ThemeId,
)
from app.services.embedding_model import EmbeddingModel
from app.services.mastery import append_activity, build_roadmap, build_today_tasks, normalize_mastery_map


class PostgresRepository:
    backend = "postgres"

    def __init__(
        self,
        dsn: str,
        *,
        embedding_model: EmbeddingModel,
        cache: NullCache | object | None = None,
    ) -> None:
        try:
            import psycopg
        except ImportError as error:
            raise RuntimeError("psycopg is not installed. Run `pip install -e .` in apps/api first.") from error

        self.psycopg = psycopg
        self.dsn = dsn
        self.embedding_model = embedding_model
        self.cache = cache or NullCache()
        self.cache_backend = getattr(self.cache, "backend", "none")
        self.current_embedding_model = embedding_model.model_name
        self.current_embedding_dims = len(self.embedding_model.embed_query("系统智能学习伙伴向量初始化"))
        self._bootstrap()

    @staticmethod
    def _profile_id(learner_id: str, theme_id: ThemeId) -> str:
        return f"{learner_id}::{theme_id}"

    def get_profile(self, learner_id: str, theme_id: ThemeId = DEFAULT_THEME_ID) -> LearnerProfile:
        cached = self.cache.get_json(self._profile_cache_key(learner_id, theme_id))
        if cached:
            return LearnerProfile.model_validate(cached).model_copy(deep=True)

        with self._connection() as conn, conn.cursor() as cur:
            cur.execute("SELECT payload::text FROM learner_profiles WHERE learner_id = %s", (self._profile_id(learner_id, theme_id),))
            row = cur.fetchone()
        if not row:
            raise KeyError(f"unknown learner_id/theme_id: {learner_id}/{theme_id}")

        profile = LearnerProfile.model_validate(json.loads(row[0]))
        self.cache.set_json(self._profile_cache_key(learner_id, theme_id), profile.model_dump(mode="json"))
        return profile.model_copy(deep=True)

    def save_profile(self, profile: LearnerProfile) -> LearnerProfile:
        normalized = normalize_mastery_map(profile.theme_id, profile.mastery_map)
        stored = profile.model_copy(update={"mastery_map": normalized}, deep=True)

        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO learner_profiles (learner_id, payload, updated_at)
                VALUES (%s, %s::jsonb, NOW())
                ON CONFLICT (learner_id)
                DO UPDATE SET payload = EXCLUDED.payload, updated_at = NOW()
                """,
                (self._profile_id(stored.learner_id, stored.theme_id), self._model_json(stored)),
            )

        self.cache.set_json(
            self._profile_cache_key(stored.learner_id, stored.theme_id),
            stored.model_dump(mode="json"),
        )
        self.cache.delete(self._snapshot_cache_key(stored.learner_id, stored.theme_id))
        return stored.model_copy(deep=True)

    def build_snapshot(self, learner_id: str, theme_id: ThemeId = DEFAULT_THEME_ID) -> LearnerSnapshot:
        cached = self.cache.get_json(self._snapshot_cache_key(learner_id, theme_id))
        if cached:
            return LearnerSnapshot.model_validate(cached)

        profile = self.get_profile(learner_id, theme_id)
        normalized = normalize_mastery_map(profile.theme_id, profile.mastery_map)
        theme = THEME_BY_ID[profile.theme_id]
        snapshot = LearnerSnapshot(
            learner_id=profile.learner_id,
            theme_id=profile.theme_id,
            theme_title=theme.title,
            goals=profile.goals,
            mastery_map=normalized,
            roadmap=build_roadmap(profile.theme_id, normalized),
            today_tasks=build_today_tasks(profile.theme_id, normalized),
            recent_activity=profile.recent_activity[:6],
        )
        self.cache.set_json(self._snapshot_cache_key(learner_id, theme_id), snapshot.model_dump(mode="json"))
        return snapshot

    def list_resources(self, tag_ids: list[str] | None = None) -> list[ResourceChunk]:
        with self._connection() as conn, conn.cursor() as cur:
            if tag_ids:
                cur.execute(
                    """
                    SELECT id, title, url, type, estimated_minutes, content, tags
                    FROM resource_chunks
                    WHERE tags && %s::text[]
                    ORDER BY created_at ASC, id ASC
                    """,
                    (tag_ids,),
                )
            else:
                cur.execute(
                    """
                    SELECT id, title, url, type, estimated_minutes, content, tags
                    FROM resource_chunks
                    ORDER BY created_at ASC, id ASC
                    """
                )
            rows = cur.fetchall()
        return [self._resource_from_row(row) for row in rows]

    def semantic_search_resources(
        self,
        query: str,
        *,
        tag_ids: list[KnowledgeNodeId] | None = None,
        top_k: int = 4,
        min_similarity: float = 0.1,
    ) -> list[ResourceChunk]:
        candidates = self.list_resources(tag_ids)
        if not candidates:
            return []

        if not query.strip():
            return sorted(candidates, key=lambda resource: resource.estimated_minutes)[:top_k]

        query_embedding = self.embedding_model.embed_query(query)
        vector_literal = self._vector_literal(query_embedding)

        where_parts = [
            "embedding_model = %s",
            "embedding_dims = %s",
            "(1 - (embedding <=> %s::vector)) >= %s",
        ]
        params: list[object] = [
            self.current_embedding_model,
            self.current_embedding_dims,
            vector_literal,
            min_similarity,
        ]
        if tag_ids:
            where_parts.append("tags && %s::text[]")
            params.append(tag_ids)
        params.extend([vector_literal, top_k])

        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT id, title, url, type, estimated_minutes, content, tags
                FROM resource_chunks
                WHERE {' AND '.join(where_parts)}
                ORDER BY embedding <=> %s::vector ASC, estimated_minutes ASC, created_at ASC
                LIMIT %s
                """,
                params,
            )
            rows = cur.fetchall()

        if rows:
            return [self._resource_from_row(row) for row in rows]
        if tag_ids:
            return sorted(candidates, key=lambda resource: resource.estimated_minutes)[:top_k]
        return []

    def add_recommendation(self, bundle: RecommendationBundle) -> RecommendationBundle:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO recommendations (learner_id, payload)
                VALUES (%s, %s::jsonb)
                """,
                (self._profile_id(bundle.learner_id, bundle.theme_id), self._model_json(bundle)),
            )

        profile = self.get_profile(bundle.learner_id, bundle.theme_id)
        profile.recent_activity = append_activity(
            profile.recent_activity,
            activity_type="recommendation_generated",
            title="生成学习推荐",
            description=f"系统围绕 {', '.join(bundle.target_nodes)} 生成了新的学习建议。",
            node_id=bundle.target_nodes[0] if bundle.target_nodes else None,
        )
        self.save_profile(profile)
        return bundle

    def add_exercise(self, exercise_pack: ExercisePack) -> ExercisePack:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO exercises (id, learner_id, payload)
                VALUES (%s, %s, %s::jsonb)
                ON CONFLICT (id)
                DO UPDATE SET payload = EXCLUDED.payload, learner_id = EXCLUDED.learner_id
                """,
                (exercise_pack.id, self._profile_id(exercise_pack.learner_id, exercise_pack.theme_id), self._model_json(exercise_pack)),
            )

        self.cache.set_json(self._exercise_cache_key(exercise_pack.id), exercise_pack.model_dump(mode="json"))
        profile = self.get_profile(exercise_pack.learner_id, exercise_pack.theme_id)
        profile.recent_activity = append_activity(
            profile.recent_activity,
            activity_type="exercise_generated",
            title="生成练习题",
            description=f"系统为 {NODE_BY_ID[exercise_pack.node].title} 生成了一组 {exercise_pack.difficulty} 难度练习。",
            node_id=exercise_pack.node,
        )
        self.save_profile(profile)
        return exercise_pack

    def get_exercise(self, exercise_id: str) -> ExercisePack:
        cached = self.cache.get_json(self._exercise_cache_key(exercise_id))
        if cached:
            return ExercisePack.model_validate(cached).model_copy(deep=True)

        with self._connection() as conn, conn.cursor() as cur:
            cur.execute("SELECT payload::text FROM exercises WHERE id = %s", (exercise_id,))
            row = cur.fetchone()
        if not row:
            raise KeyError(f"unknown exercise_id: {exercise_id}")

        exercise = ExercisePack.model_validate(json.loads(row[0]))
        self.cache.set_json(self._exercise_cache_key(exercise_id), exercise.model_dump(mode="json"))
        return exercise.model_copy(deep=True)

    def next_exercise_id(self) -> str:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute("SELECT nextval('exercise_seq')")
            sequence_value = cur.fetchone()[0]
        return f"exercise-{sequence_value}"

    def append_question_activity(
        self,
        learner_id: str,
        theme_id: ThemeId,
        node_id: str | None,
        question: str,
    ) -> None:
        profile = self.get_profile(learner_id, theme_id)
        profile.recent_activity = append_activity(
            profile.recent_activity,
            activity_type="question_asked",
            title="提出学习问题",
            description=f"问题摘要：{question[:40]}",
            node_id=node_id,
        )
        self.save_profile(profile)

    def update_mastery(
        self,
        learner_id: str,
        theme_id: ThemeId,
        node_id: str,
        progress: MasteryProgress,
    ) -> MasteryProgress:
        profile = self.get_profile(learner_id, theme_id)
        profile.mastery_map[node_id] = progress
        profile.recent_activity = append_activity(
            profile.recent_activity,
            activity_type="exercise_submitted",
            title="提交练习",
            description=f"{NODE_BY_ID[node_id].title} 的掌握度已更新到 {int(progress.mastery_score * 100)}%。",
            node_id=node_id,
        )
        self.save_profile(profile)
        return progress

    def add_content(self, request: ContentUploadRequest, tag_result: list[str]) -> IngestionJob:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute("SELECT nextval('ingestion_seq')")
            job_id = f"ingestion-{cur.fetchone()[0]}"
            job = IngestionJob(
                job_id=job_id,
                theme_id=request.theme_id,
                source_type=request.source_type,
                tag_result=tag_result,
                status="completed",
            )
            cur.execute(
                """
                INSERT INTO ingestion_jobs (job_id, payload)
                VALUES (%s, %s::jsonb)
                ON CONFLICT (job_id)
                DO UPDATE SET payload = EXCLUDED.payload
                """,
                (job_id, self._model_json(job)),
            )

            raw_content = (request.content or "").strip()
            chunks = [chunk.strip() for chunk in raw_content.split("\n\n") if chunk.strip()] or [raw_content]
            default_node = THEME_BY_ID[request.theme_id].node_ids[0]

            for chunk in chunks[:3]:
                cur.execute("SELECT nextval('resource_seq')")
                resource_id = f"res-upload-{cur.fetchone()[0]}"
                resource = ResourceChunk(
                    id=resource_id,
                    title=request.title or "未命名资料",
                    url=request.url or f"https://uploaded.local/{resource_id}",
                    type="note" if request.source_type != "link" else "article",
                    estimated_minutes=8,
                    content=chunk,
                    tags=tag_result or [default_node],
                )
                self._store_resource(cur, resource)
        return job

    def _bootstrap(self) -> None:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS learner_profiles (
                    learner_id TEXT PRIMARY KEY,
                    payload JSONB NOT NULL,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS resource_chunks (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    url TEXT NOT NULL,
                    type TEXT NOT NULL,
                    estimated_minutes INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    tags TEXT[] NOT NULL,
                    embedding vector NOT NULL,
                    embedding_model TEXT NOT NULL,
                    embedding_dims INTEGER NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS exercises (
                    id TEXT PRIMARY KEY,
                    learner_id TEXT NOT NULL,
                    payload JSONB NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS recommendations (
                    id BIGSERIAL PRIMARY KEY,
                    learner_id TEXT NOT NULL,
                    payload JSONB NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS ingestion_jobs (
                    job_id TEXT PRIMARY KEY,
                    payload JSONB NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
            cur.execute("CREATE SEQUENCE IF NOT EXISTS exercise_seq START 1")
            cur.execute("CREATE SEQUENCE IF NOT EXISTS ingestion_seq START 1")
            cur.execute("CREATE SEQUENCE IF NOT EXISTS resource_seq START 100")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_resource_chunks_tags ON resource_chunks USING GIN(tags)")

            for theme_id in THEME_BY_ID:
                profile_id = self._profile_id("demo-learner", theme_id)
                cur.execute("SELECT 1 FROM learner_profiles WHERE learner_id = %s", (profile_id,))
                if not cur.fetchone():
                    self._upsert_profile(cur, build_demo_profile(theme_id))

            cur.execute("SELECT COUNT(*) FROM resource_chunks")
            if cur.fetchone()[0] == 0:
                for resource in iter_seed_resources():
                    self._store_resource(cur, resource)

        self._refresh_resource_embeddings_if_needed()

    def _refresh_resource_embeddings_if_needed(self) -> None:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, title, url, type, estimated_minutes, content, tags, embedding_model, embedding_dims
                FROM resource_chunks
                ORDER BY created_at ASC, id ASC
                """
            )
            rows = cur.fetchall()
            stale_resources: list[ResourceChunk] = []
            stale_ids: list[str] = []
            for row in rows:
                if row[7] != self.current_embedding_model or row[8] != self.current_embedding_dims:
                    stale_ids.append(row[0])
                    stale_resources.append(self._resource_from_row(row[:7]))

            if not stale_resources:
                return

            embeddings = self.embedding_model.embed_documents(
                [self._resource_embedding_text(resource) for resource in stale_resources]
            )
            for resource_id, embedding in zip(stale_ids, embeddings, strict=True):
                cur.execute(
                    """
                    UPDATE resource_chunks
                    SET embedding = %s::vector,
                        embedding_model = %s,
                        embedding_dims = %s
                    WHERE id = %s
                    """,
                    (
                        self._vector_literal(embedding),
                        self.current_embedding_model,
                        self.current_embedding_dims,
                        resource_id,
                    ),
                )

    def _store_resource(self, cur, resource: ResourceChunk) -> None:
        embedding = self.embedding_model.embed_query(self._resource_embedding_text(resource))
        cur.execute(
            """
            INSERT INTO resource_chunks (
                id, title, url, type, estimated_minutes, content, tags, embedding, embedding_model, embedding_dims
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s::text[], %s::vector, %s, %s)
            ON CONFLICT (id)
            DO UPDATE SET
                title = EXCLUDED.title,
                url = EXCLUDED.url,
                type = EXCLUDED.type,
                estimated_minutes = EXCLUDED.estimated_minutes,
                content = EXCLUDED.content,
                tags = EXCLUDED.tags,
                embedding = EXCLUDED.embedding,
                embedding_model = EXCLUDED.embedding_model,
                embedding_dims = EXCLUDED.embedding_dims
            """,
            (
                resource.id,
                resource.title,
                resource.url,
                resource.type,
                resource.estimated_minutes,
                resource.content,
                resource.tags,
                self._vector_literal(embedding),
                self.current_embedding_model,
                self.current_embedding_dims,
            ),
        )

    def _upsert_profile(self, cur, profile: LearnerProfile) -> None:
        cur.execute(
            """
            INSERT INTO learner_profiles (learner_id, payload, updated_at)
            VALUES (%s, %s::jsonb, NOW())
            ON CONFLICT (learner_id)
            DO UPDATE SET payload = EXCLUDED.payload, updated_at = NOW()
            """,
            (self._profile_id(profile.learner_id, profile.theme_id), self._model_json(profile)),
        )

    def _connection(self):
        return self.psycopg.connect(self.dsn, autocommit=True)

    @staticmethod
    def _model_json(model) -> str:
        return json.dumps(model.model_dump(mode="json"), ensure_ascii=False)

    @staticmethod
    def _resource_from_row(row) -> ResourceChunk:
        return ResourceChunk(
            id=row[0],
            title=row[1],
            url=row[2],
            type=row[3],
            estimated_minutes=row[4],
            content=row[5],
            tags=list(row[6]),
        )

    @staticmethod
    def _vector_literal(vector: list[float]) -> str:
        return "[" + ",".join(f"{value:.8f}" for value in vector) + "]"

    @staticmethod
    def _resource_embedding_text(resource: ResourceChunk) -> str:
        tag_text = " ".join(f"{NODE_BY_ID[tag].title} {NODE_BY_ID[tag].summary}" for tag in resource.tags if tag in NODE_BY_ID)
        return "\n".join(part for part in [resource.title, tag_text, resource.content] if part)

    @staticmethod
    def _profile_cache_key(learner_id: str, theme_id: ThemeId) -> str:
        return f"learner:profile:{learner_id}:{theme_id}"

    @staticmethod
    def _snapshot_cache_key(learner_id: str, theme_id: ThemeId) -> str:
        return f"learner:snapshot:{learner_id}:{theme_id}"

    @staticmethod
    def _exercise_cache_key(exercise_id: str) -> str:
        return f"exercise:{exercise_id}"
