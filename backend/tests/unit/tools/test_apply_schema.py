"""Unit tests for the SQL statement splitter in daystar.tools.apply_schema."""

from pathlib import Path

from daystar.tools.apply_schema import DEFAULT_SCHEMA_PATH, split_statements


def test_splits_simple_statements():
    sql = "CREATE TABLE a (id INT); CREATE TABLE b (id INT);"
    assert split_statements(sql) == ["CREATE TABLE a (id INT)", "CREATE TABLE b (id INT)"]


def test_drops_blank_and_comment_only_chunks():
    sql = """
    -- a leading comment
    CREATE TABLE a (id INT);

    -- trailing comment only
    ;
    """
    assert split_statements(sql) == ["CREATE TABLE a (id INT)"]


def test_semicolon_inside_line_comment_does_not_split():
    # The bug that bit twice: a ';' inside an inline comment.
    sql = "CREATE TABLE a (\n  id INT -- pk; manually assigned\n);"
    stmts = split_statements(sql)
    assert len(stmts) == 1
    assert stmts[0].startswith("CREATE TABLE a (")
    assert "id INT" in stmts[0]
    assert "manually assigned" not in stmts[0]  # comment stripped


def test_block_comment_is_stripped():
    sql = "CREATE TABLE a (id INT) /* note; with semicolon */; SELECT 1;"
    assert split_statements(sql) == ["CREATE TABLE a (id INT)", "SELECT 1"]


def test_semicolon_inside_string_literal_does_not_split():
    sql = "INSERT INTO a VALUES ('x; y'); SELECT 1;"
    assert split_statements(sql) == ["INSERT INTO a VALUES ('x; y')", "SELECT 1"]


def test_double_dash_inside_string_literal_is_preserved():
    sql = "INSERT INTO a VALUES ('a -- b');"
    assert split_statements(sql) == ["INSERT INTO a VALUES ('a -- b')"]


def test_doubled_quote_escape_inside_literal():
    sql = "INSERT INTO a VALUES ('o''clock; tick'); SELECT 1;"
    assert split_statements(sql) == ["INSERT INTO a VALUES ('o''clock; tick')", "SELECT 1"]


def test_statement_without_trailing_semicolon():
    assert split_statements("SELECT 1") == ["SELECT 1"]


def test_real_schema_parses_to_well_formed_statements():
    statements = split_statements(Path(DEFAULT_SCHEMA_PATH).read_text())
    assert statements, "schema.sql produced no statements"
    for stmt in statements:
        upper = stmt.upper()
        assert upper.startswith("CREATE") or upper.startswith("DROP"), stmt
        assert "--" not in stmt  # no comment fragments leaked into a statement
