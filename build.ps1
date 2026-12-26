docker run --rm -v "${PWD}:/work" -w /work tpmsrx bash -lc "python3 tools/fetch_sdk.py && bash ./build.sh && bash ./test/run_tests.sh"
pause