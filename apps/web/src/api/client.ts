import type {
  ContentUploadRequest,
  ExerciseFeedback,
  ExercisePack,
  ExerciseSubmissionRequest,
  GenerateExerciseRequest,
  GenerateRecommendationsRequest,
  LearningTheme,
  IngestionJob,
  LearnerSnapshot,
  RecommendationBundle,
  ThemeId,
  TutorAnswer,
  TutorAskRequest
} from "@cslearning/shared-types";

// In dev we prefer same-origin /api requests so Vite can proxy them to the backend.
// This avoids host-environment mismatches such as Windows browser -> WSL localhost.
const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json"
    },
    ...init
  });

  if (!response.ok) {
    throw new Error(`Request failed: ${response.status}`);
  }

  return (await response.json()) as T;
}

export function fetchDashboard(learnerId = "demo-learner", themeId: ThemeId = "python_foundations") {
  return apiRequest<LearnerSnapshot>(`/api/dashboard?learner_id=${learnerId}&theme_id=${themeId}`);
}

export function fetchThemes() {
  return apiRequest<LearningTheme[]>("/api/themes");
}

export function generateRecommendations(payload: GenerateRecommendationsRequest) {
  return apiRequest<RecommendationBundle>("/api/recommendations/generate", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function generateExercise(payload: GenerateExerciseRequest) {
  return apiRequest<ExercisePack>("/api/exercises/generate", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function submitExercise(exerciseId: string, payload: ExerciseSubmissionRequest) {
  return apiRequest<ExerciseFeedback>(`/api/exercises/${exerciseId}/submit`, {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function uploadContent(payload: ContentUploadRequest) {
  return apiRequest<IngestionJob>("/api/content/upload", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

function parseEventBlock(block: string): { event: string; data: string } | null {
  const lines = block.split("\n");
  let event = "message";
  let data = "";

  for (const line of lines) {
    if (line.startsWith("event:")) {
      event = line.replace("event:", "").trim();
    }
    if (line.startsWith("data:")) {
      data = line.replace("data:", "").trim();
    }
  }

  if (!data) {
    return null;
  }

  return { event, data };
}

export async function streamTutorAnswer(
  payload: TutorAskRequest,
  handlers: {
    onStatus?: (message: string) => void;
    onChunk?: (message: string) => void;
    onFinal?: (answer: TutorAnswer) => void;
    onError?: (message: string) => void;
  }
) {
  const response = await fetch(`${API_BASE}/api/qa/ask`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify(payload)
  });

  if (!response.ok || !response.body) {
    throw new Error("无法建立导师问答连接");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) {
      break;
    }

    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";

    for (const block of blocks) {
      const event = parseEventBlock(block);
      if (!event) {
        continue;
      }

      const payloadData = JSON.parse(event.data) as { message?: string } | TutorAnswer;
      if (event.event === "status" && "message" in payloadData && payloadData.message) {
        handlers.onStatus?.(payloadData.message);
      } else if (event.event === "chunk" && "message" in payloadData && payloadData.message) {
        handlers.onChunk?.(payloadData.message);
      } else if (event.event === "final" && "answer" in payloadData) {
        handlers.onFinal?.(payloadData);
      } else if ("message" in payloadData && payloadData.message) {
        handlers.onError?.(payloadData.message);
      }
    }
  }
}
