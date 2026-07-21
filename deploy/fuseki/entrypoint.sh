#!/bin/sh

set -eu

# A named volume mounted at /fuseki/databases starts empty on the first run.
# Create the TDB2 location requested by Fuseki before starting the JVM.
expect_location=0
for arg in "$@"; do
    case "$arg" in
        --loc)
            expect_location=1
            ;;
        --loc=*)
            mkdir -p "${arg#--loc=}"
            expect_location=0
            break
            ;;
        *)
            if [ "$expect_location" -eq 1 ]; then
                mkdir -p "$arg"
                expect_location=0
                break
            fi
            ;;
    esac
done

exec "$JAVA_HOME/bin/java" $JAVA_OPTIONS -jar "${FUSEKI_DIR}/${FUSEKI_JAR}" "$@"
