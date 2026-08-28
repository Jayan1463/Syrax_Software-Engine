CREATE CONSTRAINT syrax_node_id IF NOT EXISTS
FOR (n:SyraxNode)
REQUIRE n.id IS UNIQUE;

CREATE INDEX syrax_node_kind IF NOT EXISTS
FOR (n:SyraxNode)
ON (n.kind);

CREATE INDEX syrax_node_qualified_name IF NOT EXISTS
FOR (n:SyraxNode)
ON (n.qualified_name);

CREATE INDEX syrax_relationship_identity IF NOT EXISTS
FOR ()-[r]-()
ON (r.identity);

CREATE INDEX syrax_relationship_kind IF NOT EXISTS
FOR ()-[r]-()
ON (r.kind);

CREATE INDEX syrax_relationship_source IF NOT EXISTS
FOR ()-[r]-()
ON (r.source);
