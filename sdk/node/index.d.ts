declare class Bloodgraph {
  private constructor();
  static open(root: string, options?: Bloodgraph.OpenOptions): Promise<Bloodgraph>;
  static openSync(root: string, options?: Bloodgraph.OpenOptions): Bloodgraph;
  static isInitialized(root: string): boolean;
  close(): void;
  getProjectRoot(): string;
  getCallCoverage(): { exhaustive: false; warning: string; unresolvedPythonImportCalls?: number };
  getNode(id: string): Bloodgraph.Node | null;
  getNodesByIds(ids: readonly string[]): Map<string, Bloodgraph.Node>;
  getNodesByName(name: string): Bloodgraph.Node[];
  getNodesByKind(kind: string): Bloodgraph.Node[];
  getNodesInFile(file: string): Bloodgraph.Node[];
  searchNodes(query: string, options?: { limit?: number }): Bloodgraph.SearchResult[];
  buildContext(input: Bloodgraph.TaskInput, options?: Bloodgraph.BuildContextOptions): Promise<string>;
  getCode(id: string): Promise<string | null>;
  findPath(fromId: string, toId: string, edgeKinds?: readonly string[]): Bloodgraph.Step[] | null;
  getImpactRadius(id: string, depth?: number, opts?: {maxNodes?: number; maxEdges?: number}): Bloodgraph.Subgraph;
  getCallers(id: string, depth?: number): Bloodgraph.Neighbor[];
  getCallees(id: string, depth?: number): Bloodgraph.Neighbor[];
}

declare namespace Bloodgraph {
  export { Bloodgraph, Bloodgraph as CodeGraph };
  export type TaskInput = string | { title: string; description?: string };
  export interface BuildContextOptions {
    maxNodes?: number;
    includeCode?: boolean;
    format?: "markdown" | "json";
  }
  export interface OpenOptions { readOnly?: true }
  export interface Node {
    id: string;
    kind: string;
    name: string;
    qualifiedName: string;
    filePath: string;
    language: string;
    startLine: number;
    endLine: number;
    startColumn: number;
    endColumn: number;
    isExported: boolean;
    signature?: string;
  }
  export interface Edge {
    source: string;
    target: string;
    kind: string;
    line?: number;
    metadata?: { viaCallback: true };
  }
  export interface Subgraph {
    nodes: Map<string, Node>;
    edges: Edge[];
    roots: string[];
    truncated?: boolean;
  }
  export interface Step { node: Node; edge: Edge | null }
  export interface Neighbor { node: Node; edge: Edge }
  export interface SearchResult { node: Node; score: number }
}

export = Bloodgraph;
