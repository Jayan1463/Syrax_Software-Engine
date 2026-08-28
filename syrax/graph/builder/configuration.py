from __future__ import annotations

from pathlib import Path

from syrax.analyzer.configuration.config import (
    ConfigurationAnalysis,
    ConfigurationAnalyzer,
    ConfigurationFile,
    DependencyManifest,
    EnvironmentVariableReference,
    ServiceConfiguration,
)
from syrax.graph.builder.static import StaticGraph
from syrax.graph.schema.nodes import GraphNode, NodeKind
from syrax.graph.schema.relationships import (
    GraphRelationship,
    RelationshipKind,
)


class ConfigurationGraphBuilder:
    """Add configuration and infrastructure discoveries to StaticGraph."""

    def __init__(self) -> None:
        self.analyzer = ConfigurationAnalyzer()

    def add_to_graph(
        self,
        root: str | Path,
        graph: StaticGraph,
    ) -> None:
        root_path = Path(root).resolve()
        analysis = self.analyzer.analyze(root_path)

        config_nodes = self._configuration_nodes(
            analysis,
            graph,
        )
        service_nodes = self._service_nodes(
            analysis.services,
            graph,
        )
        self._add_service_relationships(
            analysis.services,
            config_nodes,
            service_nodes,
            graph,
        )
        self._add_environment_relationships(
            analysis.environment_variables,
            service_nodes,
            graph,
        )
        self._add_manifest_dependencies(
            analysis.manifests,
            config_nodes,
            graph,
        )

    def _configuration_nodes(
        self,
        analysis: ConfigurationAnalysis,
        graph: StaticGraph,
    ) -> dict[str, GraphNode]:
        nodes: dict[str, GraphNode] = {}

        for config_file in analysis.files:
            node = self._configuration_node(config_file)
            graph.add_node(node)
            nodes[config_file.path] = node

        for manifest in analysis.manifests:
            node = GraphNode.create(
                kind=NodeKind.CONFIGURATION,
                name=manifest.path,
                qualified_name=f"configuration:{manifest.path}",
                file=manifest.path,
                line=1,
                metadata={
                    "format": manifest.format,
                    "ecosystem": manifest.ecosystem,
                    "runtime_versions": ",".join(
                        manifest.runtime_versions
                    ),
                },
            )
            graph.add_node(node)
            nodes[manifest.path] = node

        return nodes

    @staticmethod
    def _service_nodes(
        services: tuple[ServiceConfiguration, ...],
        graph: StaticGraph,
    ) -> dict[tuple[str, str], GraphNode]:
        nodes: dict[tuple[str, str], GraphNode] = {}

        for service in services:
            node = GraphNode.create(
                kind=NodeKind.SERVICE,
                name=service.name,
                qualified_name=f"service:{service.name}",
                file=service.file,
                line=service.line,
                metadata={
                    "source": service.source,
                    "image": service.image or "",
                    "build": service.build or "",
                    "runtime": service.runtime or "",
                    "ports": ",".join(service.ports),
                    "volumes": ",".join(service.volumes),
                    "networks": ",".join(service.networks),
                    "environment": ",".join(service.environment),
                },
            )
            graph.add_node(node)
            nodes[(service.file, service.name)] = node

        return nodes

    @staticmethod
    def _add_service_relationships(
        services: tuple[ServiceConfiguration, ...],
        config_nodes: dict[str, GraphNode],
        service_nodes: dict[tuple[str, str], GraphNode],
        graph: StaticGraph,
    ) -> None:
        for service in services:
            config_node = config_nodes.get(service.file)
            service_node = service_nodes.get(
                (
                    service.file,
                    service.name,
                )
            )

            if config_node is None or service_node is None:
                continue

            graph.add_relationship(
                GraphRelationship.create(
                    source_id=config_node.id,
                    target_id=service_node.id,
                    kind=RelationshipKind.CONFIGURES,
                    confidence=service.confidence,
                    source=service.source,
                    file=service.file,
                    line=service.line,
                    metadata={
                        "ports": ",".join(service.ports),
                        "volumes": ",".join(service.volumes),
                        "networks": ",".join(service.networks),
                    },
                )
            )

    @staticmethod
    def _add_environment_relationships(
        references: tuple[
            EnvironmentVariableReference,
            ...
        ],
        service_nodes: dict[tuple[str, str], GraphNode],
        graph: StaticGraph,
    ) -> None:
        module_nodes = {
            node.file: node
            for node in graph.nodes.values()
            if node.kind == NodeKind.MODULE and node.file
        }
        configured_services: dict[str, GraphNode] = {}
        for service_node in service_nodes.values():
            for env_name in service_node.metadata_dict.get(
                "environment",
                "",
            ).split(","):
                if env_name:
                    configured_services[env_name] = service_node

        for reference in references:
            env_node = GraphNode.create(
                kind=NodeKind.ENVIRONMENT_VARIABLE,
                name=reference.name,
                qualified_name=f"env:{reference.name}",
                file=reference.file,
                line=reference.line,
                column=reference.column,
                metadata={
                    "expression": reference.expression,
                },
            )
            graph.add_node(env_node)

            target = module_nodes.get(reference.file)
            if target is not None:
                graph.add_relationship(
                    GraphRelationship.create(
                        source_id=env_node.id,
                        target_id=target.id,
                        kind=RelationshipKind.USED_BY,
                        confidence=reference.confidence,
                        source="static_configuration",
                        file=reference.file,
                        line=reference.line,
                        column=reference.column,
                        metadata={
                            "expression": reference.expression,
                        },
                    )
                )

            service_node = configured_services.get(
                reference.name
            )
            if service_node is not None:
                graph.add_relationship(
                    GraphRelationship.create(
                        source_id=env_node.id,
                        target_id=service_node.id,
                        kind=RelationshipKind.USED_BY,
                        confidence=0.9,
                        source="static_configuration",
                        file=reference.file,
                        line=reference.line,
                        column=reference.column,
                    )
                )

    @staticmethod
    def _add_manifest_dependencies(
        manifests: tuple[DependencyManifest, ...],
        config_nodes: dict[str, GraphNode],
        graph: StaticGraph,
    ) -> None:
        for manifest in manifests:
            config_node = config_nodes.get(manifest.path)

            if config_node is None:
                continue

            for dependency in manifest.dependencies:
                dependency_node = GraphNode.create(
                    kind=NodeKind.EXTERNAL_SERVICE,
                    name=dependency,
                    qualified_name=(
                        f"{manifest.ecosystem}:package:{dependency}"
                    ),
                    metadata={
                        "ecosystem": manifest.ecosystem,
                        "source": manifest.path,
                    },
                )
                graph.add_node(dependency_node)
                graph.add_relationship(
                    GraphRelationship.create(
                        source_id=config_node.id,
                        target_id=dependency_node.id,
                        kind=RelationshipKind.DEPENDS_ON,
                        confidence=manifest.confidence,
                        source="dependency_manifest",
                        file=manifest.path,
                        line=1,
                        metadata={
                            "ecosystem": manifest.ecosystem,
                        },
                    )
                )

    @staticmethod
    def _configuration_node(
        config_file: ConfigurationFile,
    ) -> GraphNode:
        return GraphNode.create(
            kind=NodeKind.CONFIGURATION,
            name=config_file.path,
            qualified_name=f"configuration:{config_file.path}",
            file=config_file.path,
            line=config_file.line,
            metadata={
                "format": config_file.format,
            },
        )
