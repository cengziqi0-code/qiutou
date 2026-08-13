def test_app_imports():
    from qiutou.app import app

    assert app.title == "秋投"
