export type ThemeId = "python_foundations" | "data_structures" | "algorithms";
export type KnowledgeNodeId = string;
export type ResourceType = "article" | "video" | "interactive" | "note";
export type SourceType = "pdf" | "markdown" | "link";
export type DifficultyLevel = "easy" | "medium" | "hard";
export type ExerciseQuestionType = "multiple_choice" | "code_reading" | "short_answer";
export type ActivityType =
  | "resource_completed"
  | "exercise_generated"
  | "exercise_submitted"
  | "question_asked"
  | "recommendation_generated";

export interface LearningTheme {
  id: ThemeId;
  title: string;
  description: string;
  goals: string[];
  node_ids: KnowledgeNodeId[];
}

export interface KnowledgeNode {
  id: KnowledgeNodeId;
  theme_id: ThemeId;
  title: string;
  summary: string;
  prerequisites: KnowledgeNodeId[];
  keywords: string[];
}

export interface MasteryProgress {
  node_id: KnowledgeNodeId;
  title: string;
  mastery_score: number;
  confidence: number;
  last_activity_at: string | null;
  status: "locked" | "learning" | "ready" | "mastered";
}

export interface TodayTask {
  id: string;
  kind: "review" | "practice" | "read" | "ask";
  title: string;
  target_node_id: KnowledgeNodeId;
  estimated_minutes: number;
  reason: string;
}

export interface ActivityEvent {
  id: string;
  type: ActivityType;
  title: string;
  description: string;
  node_id: KnowledgeNodeId | null;
  created_at: string;
}

export interface RoadmapItem {
  node_id: KnowledgeNodeId;
  title: string;
  prerequisite_titles: string[];
  status: "locked" | "available" | "in_progress" | "completed";
}

export interface LearnerSnapshot {
  learner_id: string;
  theme_id: ThemeId;
  theme_title: string;
  goals: string[];
  mastery_map: Record<KnowledgeNodeId, MasteryProgress>;
  roadmap: RoadmapItem[];
  today_tasks: TodayTask[];
  recent_activity: ActivityEvent[];
}

export interface RecommendationItem {
  id: string;
  node_id: KnowledgeNodeId;
  title: string;
  url: string;
  type: ResourceType;
  reason: string;
  estimated_minutes: number;
}

export interface RecommendationBundle {
  learner_id: string;
  theme_id: ThemeId;
  target_nodes: KnowledgeNodeId[];
  items: RecommendationItem[];
  discovered_resource_count: number;
  discovered_resource_titles: string[];
  discovery_message: string;
  next_action: string;
  generated_at: string;
}

export interface GenerateRecommendationsRequest {
  learner_id: string;
  theme_id: ThemeId;
}

export interface ExerciseQuestion {
  id: string;
  type: ExerciseQuestionType;
  prompt: string;
  options?: string[];
  answer?: string;
  hint: string;
}

export interface ExercisePack {
  id: string;
  learner_id: string;
  theme_id: ThemeId;
  node: KnowledgeNodeId;
  node_title: string;
  difficulty: DifficultyLevel;
  questions: ExerciseQuestion[];
  hints: string[];
  rubric: string[];
  reference_answers: string[];
  generated_at: string;
}

export interface GenerateExerciseRequest {
  learner_id: string;
  theme_id: ThemeId;
  target_node_id: KnowledgeNodeId;
}

export interface ExerciseSubmissionRequest {
  learner_id: string;
  theme_id: ThemeId;
  answers: Record<string, string>;
}

export interface ExerciseFeedback {
  exercise_id: string;
  learner_id: string;
  theme_id: ThemeId;
  score_band: "needs_support" | "developing" | "proficient";
  strengths: string[];
  mistakes: string[];
  next_resources: RecommendationItem[];
  updated_mastery: MasteryProgress;
}

export interface TutorCitation {
  resource_id: string;
  title: string;
  snippet: string;
  url: string;
}

export interface TutorAnswer {
  learner_id: string;
  theme_id: ThemeId;
  node_id: KnowledgeNodeId | null;
  answer: string;
  citations: TutorCitation[];
  confidence: number;
  suggested_next_step: string;
}

export interface TutorAskRequest {
  learner_id: string;
  theme_id: ThemeId;
  question: string;
  node_id?: KnowledgeNodeId;
}

export interface TutorStreamEvent {
  type: "status" | "chunk" | "final" | "error";
  payload: string | TutorAnswer;
}

export interface ContentUploadRequest {
  source_type: SourceType;
  theme_id: ThemeId;
  title?: string;
  url?: string;
  content?: string;
}

export interface IngestionJob {
  job_id: string;
  theme_id: ThemeId;
  source_type: SourceType;
  tag_result: KnowledgeNodeId[];
  status: "queued" | "completed";
}

export const DEFAULT_THEME_ID: ThemeId = "python_foundations";

export const LEARNING_THEMES: LearningTheme[] = [
  {
    id: "python_foundations",
    title: "Python 基础",
    description: "聚焦语法、控制流、函数与常用数据类型，建立扎实的编程基本功。",
    goals: ["系统学习 Python 基础", "建立独立写代码与调试的能力"],
    node_ids: ["variables", "conditionals", "loops", "functions", "collections", "strings"]
  },
  {
    id: "data_structures",
    title: "数据结构",
    description: "围绕经典数据结构理解组织方式、操作成本与典型应用场景。",
    goals: ["建立常见数据结构直觉", "能根据问题选择合适的数据结构"],
    node_ids: ["stack_queue", "linked_list", "trees", "graphs", "heaps"]
  },
  {
    id: "algorithms",
    title: "算法思维",
    description: "训练递归、复杂度分析、查找与动态规划等问题求解能力。",
    goals: ["形成算法分析思维", "能解释常见算法的核心策略与复杂度"],
    node_ids: ["recursion", "complexity", "sorting_searching", "binary_search", "dynamic_programming"]
  }
];

export const KNOWLEDGE_NODES: KnowledgeNode[] = [
  {
    id: "variables",
    theme_id: "python_foundations",
    title: "变量",
    summary: "理解变量、赋值和基本数据类型。",
    prerequisites: [],
    keywords: ["变量", "赋值", "数据类型", "int", "float", "bool"]
  },
  {
    id: "conditionals",
    theme_id: "python_foundations",
    title: "条件",
    summary: "掌握 if/elif/else 与布尔表达式。",
    prerequisites: ["variables"],
    keywords: ["条件", "if", "elif", "else", "布尔", "判断"]
  },
  {
    id: "loops",
    theme_id: "python_foundations",
    title: "循环",
    summary: "掌握 for、while 和循环控制。",
    prerequisites: ["variables", "conditionals"],
    keywords: ["循环", "for", "while", "range", "迭代"]
  },
  {
    id: "functions",
    theme_id: "python_foundations",
    title: "函数",
    summary: "掌握参数、返回值和函数抽象。",
    prerequisites: ["loops"],
    keywords: ["函数", "参数", "返回值", "def"]
  },
  {
    id: "collections",
    theme_id: "python_foundations",
    title: "列表/字典",
    summary: "熟悉常见集合类型与遍历方式。",
    prerequisites: ["loops"],
    keywords: ["列表", "字典", "集合", "list", "dict"]
  },
  {
    id: "strings",
    theme_id: "python_foundations",
    title: "字符串",
    summary: "掌握字符串处理、切片和格式化。",
    prerequisites: ["variables"],
    keywords: ["字符串", "切片", "格式化", "f-string"]
  },
  {
    id: "stack_queue",
    theme_id: "data_structures",
    title: "栈/队列",
    summary: "理解栈与队列的行为与应用。",
    prerequisites: [],
    keywords: ["栈", "队列", "先进先出", "后进先出"]
  },
  {
    id: "linked_list",
    theme_id: "data_structures",
    title: "链表",
    summary: "理解链表结构、遍历和插入删除。",
    prerequisites: [],
    keywords: ["链表", "节点", "指针", "next"]
  },
  {
    id: "trees",
    theme_id: "data_structures",
    title: "树",
    summary: "掌握树的层次结构与遍历。",
    prerequisites: ["linked_list"],
    keywords: ["树", "二叉树", "遍历", "根节点", "叶子节点"]
  },
  {
    id: "graphs",
    theme_id: "data_structures",
    title: "图",
    summary: "理解图的节点、边以及常见遍历思路。",
    prerequisites: ["trees"],
    keywords: ["图", "节点", "边", "dfs", "bfs", "邻接表"]
  },
  {
    id: "heaps",
    theme_id: "data_structures",
    title: "堆",
    summary: "理解堆的有序性质与优先队列应用。",
    prerequisites: ["trees"],
    keywords: ["堆", "优先队列", "最大堆", "最小堆"]
  },
  {
    id: "recursion",
    theme_id: "algorithms",
    title: "递归",
    summary: "理解递归定义、边界条件与问题拆解。",
    prerequisites: [],
    keywords: ["递归", "终止条件", "子问题", "调用自身"]
  },
  {
    id: "complexity",
    theme_id: "algorithms",
    title: "复杂度",
    summary: "理解时间复杂度与空间复杂度。",
    prerequisites: [],
    keywords: ["复杂度", "时间复杂度", "空间复杂度", "big o", "O("]
  },
  {
    id: "sorting_searching",
    theme_id: "algorithms",
    title: "排序/查找",
    summary: "理解常见排序与查找算法的思想。",
    prerequisites: ["complexity"],
    keywords: ["排序", "查找", "冒泡", "插入", "归并", "搜索"]
  },
  {
    id: "binary_search",
    theme_id: "algorithms",
    title: "二分查找",
    summary: "掌握有序区间中折半缩小搜索范围的思想。",
    prerequisites: ["sorting_searching"],
    keywords: ["二分查找", "折半", "有序数组", "left", "right", "mid"]
  },
  {
    id: "dynamic_programming",
    theme_id: "algorithms",
    title: "动态规划",
    summary: "理解状态定义、转移方程与重复子问题。",
    prerequisites: ["recursion", "complexity"],
    keywords: ["动态规划", "dp", "状态转移", "子问题", "记忆化"]
  }
];
