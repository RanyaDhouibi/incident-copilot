from copilot.services.api_keys import KEY_PREFIX, generate_key, hash_key


def test_generated_key_has_the_prefix_and_43_random_characters() -> None:
    key = generate_key()

    assert key.startswith(KEY_PREFIX)
    assert len(key) == len(KEY_PREFIX) + 43


def test_generated_keys_are_all_different() -> None:
    assert len({generate_key() for _ in range(50)}) == 50


def test_hash_is_stable_and_has_64_hexadecimal_characters() -> None:
    digest = hash_key("icp_example")

    assert digest == hash_key("icp_example")
    assert len(digest) == 64
    assert set(digest) <= set("0123456789abcdef")


def test_different_keys_have_different_hashes() -> None:
    assert hash_key("icp_a") != hash_key("icp_b")


def test_hash_is_sha256() -> None:
    # Known SHA-256 test vector for "abc".
    expected = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert hash_key("abc") == expected
