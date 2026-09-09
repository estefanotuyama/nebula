declare module "dagre" {
  type NodePosition = { x: number; y: number };
  type EdgePosition = {
    height?: number;
    points: NodePosition[];
    width?: number;
    x?: number;
    y?: number;
  };
  type EdgeReference = { name: string; v: string; w: string };

  class Graph {
    constructor(options?: { multigraph?: boolean });
    setDefaultEdgeLabel(label: () => object): void;
    setGraph(config: {
      edgesep?: number;
      marginx?: number;
      marginy?: number;
      nodesep: number;
      rankdir: "LR" | "TB";
      ranksep: number;
    }): void;
    setNode(id: string, dimensions: { height: number; width: number }): void;
    setEdge(
      source: string,
      target: string,
      dimensions: { height?: number; width?: number },
      name: string,
    ): void;
    edge(reference: EdgeReference): EdgePosition;
    node(id: string): NodePosition;
    graph(): { height?: number; width?: number };
  }

  const dagre: {
    graphlib: { Graph: typeof Graph };
    layout(graph: Graph): void;
  };

  export default dagre;
}
