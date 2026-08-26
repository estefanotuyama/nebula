declare module "dagre" {
  type NodePosition = { x: number; y: number };

  class Graph {
    setDefaultEdgeLabel(label: () => object): void;
    setGraph(config: {
      nodesep: number;
      rankdir: "LR" | "TB";
      ranksep: number;
    }): void;
    setNode(id: string, dimensions: { height: number; width: number }): void;
    setEdge(source: string, target: string): void;
    node(id: string): NodePosition;
    graph(): { height?: number; width?: number };
  }

  const dagre: {
    graphlib: { Graph: new () => Graph };
    layout(graph: Graph): void;
  };

  export default dagre;
}
