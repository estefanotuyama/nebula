"""Seed data for development: folder hierarchy and sample studies with blocks."""

FOLDER_TREE: dict = {
    "2026": {
        "26.1": ["BD2", "Redes", "Eng. Software", "Compiladores"],
    },
    "2025": {
        "25.1": [],
        "25.2": [],
    },
}

STUDIES_BY_FOLDER: dict[str, list[dict]] = {
    "BD2": [
        {
            "title": "Relational Algebra and Query Optimization",
            "summary": "Covers relational algebra operations, query trees, and cost-based optimization strategies used by modern DBMS engines.",
            "language": "en",
            "source_filename": "bd2-lecture-01.pdf",
            "source_file_url": "/uploads/bd2-lecture-01.pdf",
            "total_slides": 42,
            "blocks": [
                {
                    "type": "heading",
                    "level": 1,
                    "text": "Relational Algebra",
                    "source_slides": [1],
                },
                {
                    "type": "text",
                    "content": "Relational algebra is the theoretical foundation behind SQL and every relational database management system. It provides a set of operations that take one or two relations as input and produce a new relation as output, enabling a formal framework for reasoning about data manipulation.",
                    "style": "lead",
                    "source_slides": [2, 3],
                },
                {
                    "type": "callout",
                    "variant": "definition",
                    "title": "Selection (σ)",
                    "content": "The **selection** operator σ filters tuples from a relation that satisfy a given predicate. For example, `σ_age>21(Students)` returns all students older than 21.",
                    "source_slides": [4],
                },
                {
                    "type": "callout",
                    "variant": "info",
                    "title": "Projection vs Selection",
                    "content": "Selection filters **rows** (horizontal), while projection filters **columns** (vertical). They are often combined: `π_name(σ_age>21(Students))`.",
                    "source_slides": [5],
                },
                {
                    "type": "key_points",
                    "title": "Core Operations",
                    "items": [
                        {
                            "text": "Selection (σ) — filter rows by predicate",
                            "icon": "🔍",
                        },
                        {
                            "text": "Projection (π) — select specific columns",
                            "icon": "📋",
                        },
                        {
                            "text": "Union (∪) — combine two compatible relations",
                            "icon": "➕",
                        },
                        {
                            "text": "Difference (−) — tuples in R but not in S",
                            "icon": "➖",
                        },
                        {
                            "text": "Cartesian Product (×) — all pair combinations",
                            "icon": "✖️",
                        },
                        {"text": "Rename (ρ) — change attribute names", "icon": "🏷️"},
                    ],
                    "source_slides": [6, 7],
                },
                {
                    "type": "heading",
                    "level": 2,
                    "text": "Query Optimization",
                    "source_slides": [15],
                },
                {
                    "type": "text",
                    "content": "A query optimizer transforms a declarative SQL query into an efficient execution plan. The optimizer uses equivalence rules to rewrite relational algebra expressions, then estimates the cost of each candidate plan using statistics about table sizes, index availability, and selectivity factors.",
                    "style": "default",
                    "source_slides": [16, 17],
                },
                {
                    "type": "comparison",
                    "title": "Nested Loop vs Hash Join",
                    "layout": "table",
                    "columns": [
                        {
                            "label": "Nested Loop Join",
                            "color": "amber",
                            "items": [
                                {"dimension": "Time complexity", "value": "O(n × m)"},
                                {"dimension": "Memory", "value": "O(1) extra"},
                                {
                                    "dimension": "Best for",
                                    "value": "Small inner table or indexed",
                                },
                                {
                                    "dimension": "Supports",
                                    "value": "All join predicates",
                                },
                            ],
                        },
                        {
                            "label": "Hash Join",
                            "color": "green",
                            "items": [
                                {"dimension": "Time complexity", "value": "O(n + m)"},
                                {"dimension": "Memory", "value": "O(min(n, m))"},
                                {
                                    "dimension": "Best for",
                                    "value": "Large unsorted tables",
                                },
                                {
                                    "dimension": "Supports",
                                    "value": "Equality predicates only",
                                },
                            ],
                        },
                    ],
                    "source_slides": [20, 21],
                },
                {
                    "type": "formula",
                    "latex": "C_{\\text{join}} = B_r + \\frac{B_r}{M-2} \\cdot B_s",
                    "description": "Cost of a block nested-loop join in terms of disk I/O, where the outer relation is read once and the inner relation is read once per block of the outer.",
                    "variables": [
                        {
                            "symbol": "C_{join}",
                            "meaning": "Total I/O cost (in block transfers)",
                        },
                        {
                            "symbol": "B_r",
                            "meaning": "Number of blocks in relation R (outer)",
                        },
                        {
                            "symbol": "B_s",
                            "meaning": "Number of blocks in relation S (inner)",
                        },
                        {
                            "symbol": "M",
                            "meaning": "Number of available memory buffer pages",
                        },
                    ],
                    "source_slides": [22],
                },
            ],
        },
        {
            "title": "B-Tree Indexes and Physical Storage",
            "summary": "Explains B+ tree structure, insertion and deletion algorithms, and how indexes accelerate query execution on disk-based storage.",
            "language": "en",
            "source_filename": "bd2-lecture-02.pdf",
            "source_file_url": "/uploads/bd2-lecture-02.pdf",
            "total_slides": 38,
            "blocks": [
                {
                    "type": "heading",
                    "level": 1,
                    "text": "B+ Tree Indexes",
                    "source_slides": [1],
                },
                {
                    "type": "text",
                    "content": "B+ trees are the dominant index structure in relational databases. They maintain sorted data and allow searches, sequential access, insertions, and deletions in **O(log n)** time. All actual data pointers reside in the leaf nodes, which are linked together for efficient range scans.",
                    "style": "lead",
                    "source_slides": [2, 3],
                },
                {
                    "type": "diagram",
                    "title": "B+ Tree Structure",
                    "diagram_type": "hierarchy",
                    "nodes": [
                        {
                            "id": "root",
                            "label": "[30 | 60]",
                            "description": "Root node — contains separator keys that guide search to child nodes.",
                            "style": "highlight",
                        },
                        {
                            "id": "int1",
                            "label": "[10 | 20]",
                            "description": "Internal node covering keys < 30.",
                            "style": "default",
                        },
                        {
                            "id": "int2",
                            "label": "[40 | 50]",
                            "description": "Internal node covering keys 30–59.",
                            "style": "default",
                        },
                        {
                            "id": "int3",
                            "label": "[70 | 80]",
                            "description": "Internal node covering keys ≥ 60.",
                            "style": "default",
                        },
                        {
                            "id": "leaf1",
                            "label": "10→20→",
                            "description": "Leaf node with data pointers for keys 10, 20. Linked to next leaf.",
                            "style": "muted",
                        },
                        {
                            "id": "leaf2",
                            "label": "30→40→",
                            "description": "Leaf node with data pointers for keys 30, 40.",
                            "style": "muted",
                        },
                        {
                            "id": "leaf3",
                            "label": "60→70→",
                            "description": "Leaf node with data pointers for keys 60, 70.",
                            "style": "muted",
                        },
                    ],
                    "edges": [
                        {
                            "from": "root",
                            "to": "int1",
                            "label": "< 30",
                            "style": "solid",
                        },
                        {
                            "from": "root",
                            "to": "int2",
                            "label": "30–59",
                            "style": "solid",
                        },
                        {
                            "from": "root",
                            "to": "int3",
                            "label": "≥ 60",
                            "style": "solid",
                        },
                        {
                            "from": "int1",
                            "to": "leaf1",
                            "label": None,
                            "style": "solid",
                        },
                        {
                            "from": "int2",
                            "to": "leaf2",
                            "label": None,
                            "style": "solid",
                        },
                        {
                            "from": "int3",
                            "to": "leaf3",
                            "label": None,
                            "style": "solid",
                        },
                        {
                            "from": "leaf1",
                            "to": "leaf2",
                            "label": "next",
                            "style": "dashed",
                        },
                        {
                            "from": "leaf2",
                            "to": "leaf3",
                            "label": "next",
                            "style": "dashed",
                        },
                    ],
                    "source_slides": [5, 6],
                },
                {
                    "type": "heading",
                    "level": 3,
                    "text": "Insertion Algorithm",
                    "source_slides": [10],
                },
                {
                    "type": "code",
                    "language": "sql",
                    "title": "Creating a B-Tree Index",
                    "code": "-- Create a B-tree index on the student ID column\nCREATE INDEX idx_students_id ON students USING btree (id);\n\n-- Composite index for common query patterns\nCREATE INDEX idx_enrollment_semester\n  ON enrollment (semester_id, student_id)\n  INCLUDE (grade);  -- covering index\n\n-- Verify index usage with EXPLAIN\nEXPLAIN ANALYZE\nSELECT * FROM students WHERE id = 42;",
                    "explanation": "B-tree indexes are created with `CREATE INDEX ... USING btree`. Composite indexes should list the most selective column first. The `INCLUDE` clause adds non-key columns to leaf pages, creating a **covering index** that avoids heap lookups.",
                    "source_slides": [12, 13],
                },
                {
                    "type": "callout",
                    "variant": "warning",
                    "title": "Over-indexing",
                    "content": "Every index speeds up reads but **slows down writes** — each INSERT, UPDATE, or DELETE must also update every relevant index. Avoid creating indexes on columns with low selectivity (e.g., boolean flags) or tables with heavy write workloads.",
                    "source_slides": [15],
                },
                {
                    "type": "callout",
                    "variant": "tip",
                    "title": "Partial Indexes",
                    "content": "Use `CREATE INDEX ... WHERE condition` to index only the rows you actually query. For example, `CREATE INDEX idx_active ON users (email) WHERE active = true` keeps the index small and fast.",
                    "source_slides": [16],
                },
            ],
        },
    ],
    "Redes": [
        {
            "title": "The OSI Model and TCP/IP Protocol Suite",
            "summary": "Introduces the seven-layer OSI reference model, maps it to the TCP/IP stack, and explains encapsulation at each layer.",
            "language": "en",
            "source_filename": "redes-lecture-01.pdf",
            "source_file_url": "/uploads/redes-lecture-01.pdf",
            "total_slides": 50,
            "blocks": [
                {
                    "type": "heading",
                    "level": 1,
                    "text": "The OSI Reference Model",
                    "source_slides": [1],
                },
                {
                    "type": "text",
                    "content": "The Open Systems Interconnection (OSI) model is a conceptual framework that standardizes network communication into seven abstraction layers. Each layer serves the layer above it and is served by the layer below it, enabling interoperability between different vendors and technologies.",
                    "style": "lead",
                    "source_slides": [2, 3],
                },
                {
                    "type": "timeline",
                    "title": "OSI Layers (Bottom to Top)",
                    "orientation": "vertical",
                    "steps": [
                        {
                            "label": "1 — Physical",
                            "description": "Transmits raw bits over a physical medium (cables, radio waves). Defines voltages, pin layouts, and data rates.",
                            "icon": "⚡",
                        },
                        {
                            "label": "2 — Data Link",
                            "description": "Frames data for node-to-node delivery. Handles MAC addressing, error detection (CRC), and flow control.",
                            "icon": "🔗",
                        },
                        {
                            "label": "3 — Network",
                            "description": "Routes packets across networks using logical addresses (IP). Handles fragmentation and TTL.",
                            "icon": "🌐",
                        },
                        {
                            "label": "4 — Transport",
                            "description": "Provides reliable (TCP) or unreliable (UDP) end-to-end delivery. Manages segmentation and flow control.",
                            "icon": "📦",
                        },
                        {
                            "label": "5 — Session",
                            "description": "Establishes, manages, and terminates sessions between applications.",
                            "icon": "🤝",
                        },
                        {
                            "label": "6 — Presentation",
                            "description": "Translates data formats, handles encryption and compression.",
                            "icon": "🔄",
                        },
                        {
                            "label": "7 — Application",
                            "description": "Provides network services directly to end-user applications (HTTP, FTP, SMTP, DNS).",
                            "icon": "📱",
                        },
                    ],
                    "source_slides": [4, 5, 6, 7],
                },
                {
                    "type": "callout",
                    "variant": "warning",
                    "title": "OSI vs Reality",
                    "content": "The OSI model is a **teaching tool**, not a protocol specification. Real-world protocols like TCP/IP don't map cleanly to seven layers — the internet was designed around a simpler four-layer model (Link, Internet, Transport, Application).",
                    "source_slides": [10],
                },
                {
                    "type": "comparison",
                    "title": "TCP vs UDP",
                    "layout": "cards",
                    "columns": [
                        {
                            "label": "TCP",
                            "color": "green",
                            "items": [
                                {
                                    "dimension": "Connection",
                                    "value": "Connection-oriented (3-way handshake)",
                                },
                                {
                                    "dimension": "Reliability",
                                    "value": "Guaranteed delivery with ACKs and retransmissions",
                                },
                                {
                                    "dimension": "Ordering",
                                    "value": "Preserves byte order with sequence numbers",
                                },
                                {
                                    "dimension": "Overhead",
                                    "value": "20-byte header minimum",
                                },
                                {
                                    "dimension": "Use cases",
                                    "value": "HTTP, SSH, email, file transfer",
                                },
                            ],
                        },
                        {
                            "label": "UDP",
                            "color": "amber",
                            "items": [
                                {
                                    "dimension": "Connection",
                                    "value": "Connectionless (fire-and-forget)",
                                },
                                {
                                    "dimension": "Reliability",
                                    "value": "No delivery guarantee — packets may be lost",
                                },
                                {
                                    "dimension": "Ordering",
                                    "value": "No ordering guarantee",
                                },
                                {
                                    "dimension": "Overhead",
                                    "value": "8-byte header only",
                                },
                                {
                                    "dimension": "Use cases",
                                    "value": "DNS, video streaming, gaming, VoIP",
                                },
                            ],
                        },
                    ],
                    "source_slides": [15, 16],
                },
                {
                    "type": "key_points",
                    "title": "Encapsulation at Each Layer",
                    "items": [
                        {
                            "text": "Application layer produces **data** (e.g., HTTP request)",
                            "icon": None,
                        },
                        {
                            "text": "Transport layer wraps data in a **segment** (TCP) or **datagram** (UDP)",
                            "icon": None,
                        },
                        {
                            "text": "Network layer wraps segment in a **packet** with IP header",
                            "icon": None,
                        },
                        {
                            "text": "Data Link layer wraps packet in a **frame** with MAC header and CRC trailer",
                            "icon": None,
                        },
                        {
                            "text": "Physical layer converts frame to **bits** on the wire",
                            "icon": None,
                        },
                    ],
                    "source_slides": [18, 19],
                },
            ],
        },
        {
            "title": "Routing Algorithms and IP Addressing",
            "summary": "Covers distance-vector and link-state routing algorithms, CIDR notation, subnetting, and NAT.",
            "language": "en",
            "source_filename": "redes-lecture-02.pdf",
            "source_file_url": "/uploads/redes-lecture-02.pdf",
            "total_slides": 45,
            "blocks": [
                {
                    "type": "heading",
                    "level": 1,
                    "text": "Routing Algorithms",
                    "source_slides": [1],
                },
                {
                    "type": "text",
                    "content": "Routing algorithms determine the best path for packets to travel from source to destination across interconnected networks. They are classified into two main families: **distance-vector** algorithms (which share routing tables with neighbors) and **link-state** algorithms (which build a complete topology map).",
                    "style": "default",
                    "source_slides": [2, 3],
                },
                {
                    "type": "diagram",
                    "title": "Packet Forwarding Flow",
                    "diagram_type": "flowchart",
                    "nodes": [
                        {
                            "id": "recv",
                            "label": "Receive Packet",
                            "description": "Router receives an IP packet on an ingress interface.",
                            "style": "default",
                        },
                        {
                            "id": "check_ttl",
                            "label": "TTL > 0?",
                            "description": "Check if Time-To-Live field is still positive. If zero, drop and send ICMP Time Exceeded.",
                            "style": "default",
                        },
                        {
                            "id": "lookup",
                            "label": "Route Table Lookup",
                            "description": "Longest-prefix match against the forwarding table to find next hop.",
                            "style": "highlight",
                        },
                        {
                            "id": "decrement",
                            "label": "Decrement TTL",
                            "description": "Subtract 1 from TTL and recompute header checksum.",
                            "style": "default",
                        },
                        {
                            "id": "forward",
                            "label": "Forward to Next Hop",
                            "description": "Send packet out the egress interface toward the next-hop router.",
                            "style": "default",
                        },
                        {
                            "id": "drop",
                            "label": "Drop Packet",
                            "description": "Discard packet and optionally send ICMP error message.",
                            "style": "muted",
                        },
                    ],
                    "edges": [
                        {
                            "from": "recv",
                            "to": "check_ttl",
                            "label": None,
                            "style": "solid",
                        },
                        {
                            "from": "check_ttl",
                            "to": "lookup",
                            "label": "yes",
                            "style": "solid",
                        },
                        {
                            "from": "check_ttl",
                            "to": "drop",
                            "label": "no",
                            "style": "dashed",
                        },
                        {
                            "from": "lookup",
                            "to": "decrement",
                            "label": "match found",
                            "style": "solid",
                        },
                        {
                            "from": "lookup",
                            "to": "drop",
                            "label": "no match",
                            "style": "dashed",
                        },
                        {
                            "from": "decrement",
                            "to": "forward",
                            "label": None,
                            "style": "solid",
                        },
                    ],
                    "source_slides": [8, 9],
                },
                {
                    "type": "timeline",
                    "title": "Bellman-Ford Distance Vector Steps",
                    "orientation": "horizontal",
                    "steps": [
                        {
                            "label": "Initialize",
                            "description": "Each router sets distance to itself as 0, all others as ∞.",
                            "icon": "1️⃣",
                        },
                        {
                            "label": "Exchange",
                            "description": "Each router sends its distance vector to all direct neighbors.",
                            "icon": "2️⃣",
                        },
                        {
                            "label": "Update",
                            "description": "On receiving a vector, update: D(x,y) = min(D(x,y), c(x,v) + D(v,y)).",
                            "icon": "3️⃣",
                        },
                        {
                            "label": "Converge",
                            "description": "Repeat exchange and update until no distances change.",
                            "icon": "4️⃣",
                        },
                    ],
                    "source_slides": [12, 13, 14],
                },
                {
                    "type": "callout",
                    "variant": "example",
                    "title": "CIDR Notation",
                    "content": "The address `192.168.1.0/24` means the first 24 bits are the network prefix, leaving 8 bits for host addresses (2⁸ − 2 = 254 usable hosts). A `/16` prefix yields 65,534 hosts.",
                    "source_slides": [20],
                },
                {
                    "type": "formula",
                    "latex": "\\text{Hosts} = 2^{32 - n} - 2",
                    "description": "Number of usable host addresses in a subnet, where we subtract 2 for the network address and broadcast address.",
                    "variables": [
                        {
                            "symbol": "n",
                            "meaning": "CIDR prefix length (e.g., 24 for a /24 subnet)",
                        },
                        {
                            "symbol": "32 - n",
                            "meaning": "Number of bits available for host addresses",
                        },
                    ],
                    "source_slides": [21],
                },
            ],
        },
    ],
    "Eng. Software": [
        {
            "title": "SOLID Principles and Design Patterns",
            "summary": "Presents the five SOLID principles of object-oriented design and key Gang of Four patterns with real-world examples.",
            "language": "en",
            "source_filename": "engsw-lecture-01.pdf",
            "source_file_url": "/uploads/engsw-lecture-01.pdf",
            "total_slides": 55,
            "blocks": [
                {
                    "type": "heading",
                    "level": 1,
                    "text": "SOLID Principles",
                    "source_slides": [1],
                },
                {
                    "type": "text",
                    "content": "The SOLID principles are five design guidelines that help developers build software that is easy to maintain, extend, and refactor. Introduced by Robert C. Martin, these principles form the backbone of clean object-oriented architecture and are widely adopted in enterprise software development.",
                    "style": "lead",
                    "source_slides": [2, 3],
                },
                {
                    "type": "key_points",
                    "title": "The Five Principles",
                    "items": [
                        {
                            "text": "**S** — Single Responsibility: a class should have one reason to change",
                            "icon": "1️⃣",
                        },
                        {
                            "text": "**O** — Open/Closed: open for extension, closed for modification",
                            "icon": "2️⃣",
                        },
                        {
                            "text": "**L** — Liskov Substitution: subtypes must be substitutable for base types",
                            "icon": "3️⃣",
                        },
                        {
                            "text": "**I** — Interface Segregation: prefer small, specific interfaces over fat ones",
                            "icon": "4️⃣",
                        },
                        {
                            "text": "**D** — Dependency Inversion: depend on abstractions, not concretions",
                            "icon": "5️⃣",
                        },
                    ],
                    "source_slides": [4, 5],
                },
                {
                    "type": "callout",
                    "variant": "example",
                    "title": "Open/Closed in Practice",
                    "content": "A payment system with a `PaymentProcessor` interface can support new payment methods (Pix, credit card, PayPal) by adding new classes that implement the interface — without modifying existing code.",
                    "source_slides": [8],
                },
                {
                    "type": "heading",
                    "level": 2,
                    "text": "Design Patterns: Observer",
                    "source_slides": [20],
                },
                {
                    "type": "diagram",
                    "title": "Observer Pattern",
                    "diagram_type": "cycle",
                    "nodes": [
                        {
                            "id": "subject",
                            "label": "Subject",
                            "description": "Maintains a list of observers and notifies them of state changes. Example: an event bus or a data store.",
                            "style": "highlight",
                        },
                        {
                            "id": "notify",
                            "label": "Notify All",
                            "description": "Subject iterates through its observer list and calls update() on each one.",
                            "style": "default",
                        },
                        {
                            "id": "observer",
                            "label": "Observer",
                            "description": "Receives update notification and reacts accordingly. Example: a UI component re-rendering.",
                            "style": "default",
                        },
                        {
                            "id": "update",
                            "label": "Update State",
                            "description": "Observer pulls new data from the subject or uses the pushed payload.",
                            "style": "default",
                        },
                    ],
                    "edges": [
                        {
                            "from": "subject",
                            "to": "notify",
                            "label": "state changes",
                            "style": "solid",
                        },
                        {
                            "from": "notify",
                            "to": "observer",
                            "label": "update()",
                            "style": "solid",
                        },
                        {
                            "from": "observer",
                            "to": "update",
                            "label": "process",
                            "style": "solid",
                        },
                        {
                            "from": "update",
                            "to": "subject",
                            "label": "may query",
                            "style": "dashed",
                        },
                    ],
                    "source_slides": [21, 22],
                },
                {
                    "type": "code",
                    "language": "python",
                    "title": "Observer Pattern Implementation",
                    "code": 'from abc import ABC, abstractmethod\n\nclass Observer(ABC):\n    @abstractmethod\n    def update(self, event: str, data: dict) -> None: ...\n\nclass EventBus:\n    def __init__(self):\n        self._subscribers: dict[str, list[Observer]] = {}\n\n    def subscribe(self, event: str, observer: Observer) -> None:\n        self._subscribers.setdefault(event, []).append(observer)\n\n    def publish(self, event: str, data: dict) -> None:\n        for obs in self._subscribers.get(event, []):\n            obs.update(event, data)\n\nclass Logger(Observer):\n    def update(self, event: str, data: dict) -> None:\n        print(f"[LOG] {event}: {data}")',
                    "explanation": "The `EventBus` acts as the **Subject** — it manages subscriptions and dispatches events. `Observer` is an abstract base class that concrete subscribers (like `Logger`) implement. This decouples producers from consumers.",
                    "source_slides": [23, 24],
                },
                {
                    "type": "callout",
                    "variant": "tip",
                    "title": "When to Use Patterns",
                    "content": "Design patterns are tools, not goals. Apply them when they solve a **specific problem** you're facing — not preemptively. Over-engineering with patterns is as harmful as ignoring them.",
                    "source_slides": [30],
                },
            ],
        },
        {
            "title": "Agile Methodologies and Software Testing",
            "summary": "Covers Scrum, Kanban, and XP practices alongside testing strategies: unit, integration, and end-to-end testing pyramids.",
            "language": "en",
            "source_filename": "engsw-lecture-02.pdf",
            "source_file_url": "/uploads/engsw-lecture-02.pdf",
            "total_slides": 48,
            "blocks": [
                {
                    "type": "heading",
                    "level": 1,
                    "text": "Agile Methodologies",
                    "source_slides": [1],
                },
                {
                    "type": "text",
                    "content": "Agile methodologies prioritize iterative development, customer collaboration, and rapid feedback over rigid planning. The Agile Manifesto (2001) established four core values and twelve principles that guide modern software teams toward delivering working software in short, predictable cycles.",
                    "style": "default",
                    "source_slides": [2, 3],
                },
                {
                    "type": "timeline",
                    "title": "Scrum Sprint Lifecycle",
                    "orientation": "horizontal",
                    "steps": [
                        {
                            "label": "Sprint Planning",
                            "description": "Team selects backlog items and defines the sprint goal. Typically 2-4 hours for a 2-week sprint.",
                            "icon": "📋",
                        },
                        {
                            "label": "Daily Standup",
                            "description": "15-minute sync: what did I do? what will I do? any blockers?",
                            "icon": "🗣️",
                        },
                        {
                            "label": "Development",
                            "description": "Team works on sprint backlog items. No scope changes during the sprint.",
                            "icon": "💻",
                        },
                        {
                            "label": "Sprint Review",
                            "description": "Demo working software to stakeholders and collect feedback.",
                            "icon": "🎬",
                        },
                        {
                            "label": "Retrospective",
                            "description": "Team reflects on what went well, what didn't, and how to improve.",
                            "icon": "🔄",
                        },
                    ],
                    "source_slides": [8, 9, 10],
                },
                {
                    "type": "heading",
                    "level": 2,
                    "text": "The Testing Pyramid",
                    "source_slides": [25],
                },
                {
                    "type": "callout",
                    "variant": "info",
                    "title": "Testing Pyramid Rationale",
                    "content": "The pyramid shape reflects the ideal **cost-speed tradeoff**: unit tests are fast and cheap (base), integration tests are moderate (middle), and E2E tests are slow and expensive (top). Most coverage should come from the base.",
                    "source_slides": [26],
                },
                {
                    "type": "interactive",
                    "title": "Test Suite Cost Simulator",
                    "description": "Explore how the number of tests at each pyramid level affects total execution time and maintenance cost.",
                    "widget_type": "slider_chart",
                    "config": {
                        "parameters": [
                            {
                                "name": "Unit Tests",
                                "variable": "unit",
                                "min": 0,
                                "max": 500,
                                "step": 10,
                                "default": 200,
                            },
                            {
                                "name": "Integration Tests",
                                "variable": "integration",
                                "min": 0,
                                "max": 100,
                                "step": 5,
                                "default": 40,
                            },
                            {
                                "name": "E2E Tests",
                                "variable": "e2e",
                                "min": 0,
                                "max": 30,
                                "step": 1,
                                "default": 10,
                            },
                        ],
                        "outputs": [
                            {
                                "label": "Total Execution Time (s)",
                                "expression": "unit * 0.05 + integration * 2 + e2e * 30",
                                "chart_type": "bar",
                            },
                            {
                                "label": "Monthly Maintenance (h)",
                                "expression": "unit * 0.01 + integration * 0.2 + e2e * 1.5",
                                "chart_type": "bar",
                            },
                        ],
                    },
                    "source_slides": [27, 28],
                },
                {
                    "type": "key_points",
                    "title": "Testing Best Practices",
                    "items": [
                        {
                            "text": "Write tests that verify **behavior**, not implementation details",
                            "icon": None,
                        },
                        {
                            "text": "Use real dependencies when practical; mock only at system boundaries",
                            "icon": None,
                        },
                        {
                            "text": "Keep tests independent — no shared mutable state between test cases",
                            "icon": None,
                        },
                        {
                            "text": "Name tests after the scenario: `test_expired_token_returns_401`",
                            "icon": None,
                        },
                    ],
                    "source_slides": [30, 31],
                },
            ],
        },
    ],
    "Compiladores": [
        {
            "title": "Lexical Analysis and Regular Expressions",
            "summary": "Introduces lexical analysis as the first compiler phase, covering tokenization, regular expressions, finite automata, and scanner generators.",
            "language": "en",
            "source_filename": "comp-lecture-01.pdf",
            "source_file_url": "/uploads/comp-lecture-01.pdf",
            "total_slides": 40,
            "blocks": [
                {
                    "type": "heading",
                    "level": 1,
                    "text": "Lexical Analysis",
                    "source_slides": [1],
                },
                {
                    "type": "text",
                    "content": "Lexical analysis (scanning) is the first phase of a compiler. It reads the source code character by character and groups them into **tokens** — meaningful units like keywords, identifiers, operators, and literals. The scanner also strips whitespace and comments, producing a clean token stream for the parser.",
                    "style": "lead",
                    "source_slides": [2, 3],
                },
                {
                    "type": "callout",
                    "variant": "definition",
                    "title": "Token",
                    "content": "A **token** is a pair `(type, lexeme)` where `type` is a category (e.g., `IDENTIFIER`, `NUMBER`, `IF`) and `lexeme` is the actual text matched (e.g., `count`, `42`, `if`).",
                    "source_slides": [4],
                },
                {
                    "type": "code",
                    "language": "python",
                    "title": "Simple Tokenizer",
                    "code": "import re\nfrom dataclasses import dataclass\nfrom enum import Enum, auto\n\nclass TokenType(Enum):\n    NUMBER = auto()\n    IDENT  = auto()\n    PLUS   = auto()\n    ASSIGN = auto()\n    SKIP   = auto()\n\nRULES = [\n    (TokenType.NUMBER, r'\\d+'),\n    (TokenType.IDENT,  r'[a-zA-Z_]\\w*'),\n    (TokenType.PLUS,   r'\\+'),\n    (TokenType.ASSIGN, r'='),\n    (TokenType.SKIP,   r'[ \\t]+'),\n]\n\n@dataclass\nclass Token:\n    type: TokenType\n    lexeme: str\n\ndef tokenize(source: str) -> list[Token]:\n    pattern = '|'.join(f'(?P<{t.name}>{r})' for t, r in RULES)\n    tokens = []\n    for m in re.finditer(pattern, source):\n        kind = TokenType[m.lastgroup]\n        if kind != TokenType.SKIP:\n            tokens.append(Token(kind, m.group()))\n    return tokens",
                    "explanation": "This scanner uses Python's `re.finditer` with named groups to match tokens. Each rule maps a `TokenType` to a regex pattern. The combined pattern tries all rules at each position, and `lastgroup` identifies which rule matched. Whitespace tokens (`SKIP`) are discarded.",
                    "source_slides": [8, 9, 10],
                },
                {
                    "type": "heading",
                    "level": 2,
                    "text": "Finite Automata",
                    "source_slides": [15],
                },
                {
                    "type": "diagram",
                    "title": "NFA for Regex: (a|b)*abb",
                    "diagram_type": "flowchart",
                    "nodes": [
                        {
                            "id": "q0",
                            "label": "q₀ (start)",
                            "description": "Initial state. On 'a' or 'b', stays in q0. On 'a', can also transition to q1.",
                            "style": "default",
                        },
                        {
                            "id": "q1",
                            "label": "q₁",
                            "description": "Matched first 'a' of the suffix 'abb'.",
                            "style": "default",
                        },
                        {
                            "id": "q2",
                            "label": "q₂",
                            "description": "Matched 'ab' of the suffix 'abb'.",
                            "style": "default",
                        },
                        {
                            "id": "q3",
                            "label": "q₃ (accept)",
                            "description": "Matched complete suffix 'abb'. This is the accepting state.",
                            "style": "highlight",
                        },
                    ],
                    "edges": [
                        {"from": "q0", "to": "q0", "label": "a, b", "style": "solid"},
                        {"from": "q0", "to": "q1", "label": "a", "style": "solid"},
                        {"from": "q1", "to": "q2", "label": "b", "style": "solid"},
                        {"from": "q2", "to": "q3", "label": "b", "style": "solid"},
                    ],
                    "source_slides": [16, 17],
                },
                {
                    "type": "formula",
                    "latex": "L(r) = \\{ w \\in \\Sigma^* \\mid w \\text{ matches } r \\}",
                    "description": "The language of a regular expression r is the set of all strings over alphabet Σ that match the pattern.",
                    "variables": [
                        {
                            "symbol": "L(r)",
                            "meaning": "The language (set of strings) defined by regex r",
                        },
                        {
                            "symbol": "\\Sigma^*",
                            "meaning": "Set of all possible strings over alphabet Σ",
                        },
                        {
                            "symbol": "w",
                            "meaning": "A candidate string to test against the regex",
                        },
                    ],
                    "source_slides": [18],
                },
            ],
        },
        {
            "title": "Syntax Analysis and Parsing Techniques",
            "summary": "Covers context-free grammars, parse trees, and the two main parsing strategies: top-down (LL) and bottom-up (LR).",
            "language": "en",
            "source_filename": "comp-lecture-02.pdf",
            "source_file_url": "/uploads/comp-lecture-02.pdf",
            "total_slides": 52,
            "blocks": [
                {
                    "type": "heading",
                    "level": 1,
                    "text": "Syntax Analysis (Parsing)",
                    "source_slides": [1],
                },
                {
                    "type": "text",
                    "content": "The parser takes the token stream from the scanner and builds a **parse tree** (or abstract syntax tree) that represents the grammatical structure of the program. It verifies that the token sequence conforms to the language's context-free grammar and reports syntax errors.",
                    "style": "lead",
                    "source_slides": [2, 3],
                },
                {
                    "type": "callout",
                    "variant": "definition",
                    "title": "Context-Free Grammar (CFG)",
                    "content": "A CFG is a 4-tuple **G = (V, T, P, S)** where V is a set of non-terminals, T is a set of terminals, P is a set of production rules, and S is the start symbol. Example: `E → E + T | T` and `T → id | (E)`.",
                    "source_slides": [5],
                },
                {
                    "type": "comparison",
                    "title": "Top-Down vs Bottom-Up Parsing",
                    "layout": "table",
                    "columns": [
                        {
                            "label": "Top-Down (LL)",
                            "color": "cyan",
                            "items": [
                                {
                                    "dimension": "Direction",
                                    "value": "Starts from start symbol, derives toward input",
                                },
                                {
                                    "dimension": "Tree construction",
                                    "value": "Root to leaves (pre-order)",
                                },
                                {
                                    "dimension": "Grammar restriction",
                                    "value": "No left recursion, needs left-factoring",
                                },
                                {
                                    "dimension": "Examples",
                                    "value": "Recursive descent, LL(1) table-driven",
                                },
                                {
                                    "dimension": "Error recovery",
                                    "value": "Generally better — can predict expected tokens",
                                },
                            ],
                        },
                        {
                            "label": "Bottom-Up (LR)",
                            "color": "green",
                            "items": [
                                {
                                    "dimension": "Direction",
                                    "value": "Starts from input, reduces toward start symbol",
                                },
                                {
                                    "dimension": "Tree construction",
                                    "value": "Leaves to root (reverse rightmost derivation)",
                                },
                                {
                                    "dimension": "Grammar restriction",
                                    "value": "Handles larger class of grammars including left recursion",
                                },
                                {
                                    "dimension": "Examples",
                                    "value": "SLR, LALR(1), CLR — used by yacc/bison",
                                },
                                {
                                    "dimension": "Error recovery",
                                    "value": "More complex — requires special error productions",
                                },
                            ],
                        },
                    ],
                    "source_slides": [10, 11, 12],
                },
                {
                    "type": "key_points",
                    "title": "Parse Tree vs AST",
                    "items": [
                        {
                            "text": "A **parse tree** includes every grammar symbol — verbose but faithful to the grammar",
                            "icon": None,
                        },
                        {
                            "text": "An **AST** omits syntactic sugar (parentheses, semicolons) and keeps only semantic nodes",
                            "icon": None,
                        },
                        {
                            "text": "Compilers typically build the AST directly during parsing, skipping the full parse tree",
                            "icon": None,
                        },
                    ],
                    "source_slides": [18, 19],
                },
                {
                    "type": "callout",
                    "variant": "tip",
                    "title": "Eliminating Left Recursion",
                    "content": "Replace `A → Aα | β` with `A → βA'` and `A' → αA' | ε`. This mechanical transformation makes any left-recursive grammar suitable for LL parsing.",
                    "source_slides": [14],
                },
            ],
        },
    ],
}
