# Source this file. Keeps every build tool and cache inside the project.
IC_ROOT="${IC_ROOT:-$HOME/Documents/IntegrityCore}"
export IC_ROOT
export JAVA_HOME="${JAVA_HOME:-$(/usr/libexec/java_home -v 17)}"
export ANT_HOME="$IC_ROOT/.tools/apache-ant-1.10.18"
export GRADLE_USER_HOME="$IC_ROOT/.tools/gradle"
export PATH="$JAVA_HOME/bin:$ANT_HOME/bin:$PATH"
icant() { ant "-Dlocal.repository=$IC_ROOT/.tools/m2" "-Dmaven.repo.local=$IC_ROOT/.tools/m2" "$@"; }
