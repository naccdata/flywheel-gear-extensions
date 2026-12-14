#!/bin/bash
# Sets up a gear for a local run

set -euo pipefail

GEAR=$1
FW_API_KEY=$2
FW_PATH=${3:-nacc/project-admin}
FW_CONTEXT=${4:-sandbox}  # sandbox or prod

config_dir="./gear/${GEAR}/src/docker"

echo "Setting up config for $GEAR at $config_dir"

#######################
# Basic configuration #
#######################

# Set up config using defaults from manifest
flyw gear config --new $config_dir

# Set API key
flyw gear config -i api_key=$FW_API_KEY $config_dir

# Set destination for output
flyw gear config -d $FW_PATH $config_dir

# Set the apikey_path_prefix to specified fw context (sandbox or prod)
flyw gear config -c apikey_path_prefix="/${FW_CONTEXT}/flywheel/gearbot" $config_dir
