"""
Unit tests for YouTubeResearchGraph topology and compilation (app/graph/youtube/graph.py).
"""

from app.graph.youtube.graph import YouTubeResearchGraph, create_research_graph


def test_graph_registers_all_seven_nodes(mock_async_session):
    builder = YouTubeResearchGraph(session=mock_async_session)
    state_graph = builder.build()

    expected_nodes = {
        "youtube_research",
        "persist_research",
        "ingest_transcripts",
        "context_analysis",
        "persist_analysis",
        "final_report",
        "persist_final_report",
    }
    assert expected_nodes.issubset(set(state_graph.nodes.keys()))


def test_graph_wires_linear_dag_edges(mock_async_session):
    builder = YouTubeResearchGraph(session=mock_async_session)
    state_graph = builder.build()

    expected_edges = {
        ("__start__", "youtube_research"),
        ("youtube_research", "persist_research"),
        ("persist_research", "ingest_transcripts"),
        ("ingest_transcripts", "context_analysis"),
        ("context_analysis", "persist_analysis"),
        ("persist_analysis", "final_report"),
        ("final_report", "persist_final_report"),
        ("persist_final_report", "__end__"),
    }
    assert expected_edges.issubset(set(state_graph.edges))


def test_create_research_graph_returns_compiled_graph(mock_async_session):
    compiled = create_research_graph(mock_async_session)
    assert hasattr(compiled, "ainvoke")
