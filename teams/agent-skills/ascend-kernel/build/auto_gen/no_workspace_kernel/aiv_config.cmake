set(MIX_SOURCES
)
set(AIV_SOURCES
    /mnt/workspace/gitCode/cann/tmp/cann-skills/teams/agent-skills/ascend-kernel/build/auto_gen/no_workspace_kernel/auto_gen_kernel_helloworld.cpp
    /mnt/workspace/gitCode/cann/tmp/cann-skills/teams/agent-skills/ascend-kernel/build/auto_gen/no_workspace_kernel/auto_gen_softmax_v4.cpp
)
set_source_files_properties(/mnt/workspace/gitCode/cann/tmp/cann-skills/teams/agent-skills/ascend-kernel/build/auto_gen/no_workspace_kernel/auto_gen_kernel_helloworld.cpp
    PROPERTIES COMPILE_DEFINITIONS ";auto_gen_helloworld_kernel=helloworld_0;ONE_CORE_DUMP_SIZE=1048576"
)
set_source_files_properties(/mnt/workspace/gitCode/cann/tmp/cann-skills/teams/agent-skills/ascend-kernel/build/auto_gen/no_workspace_kernel/auto_gen_softmax_v4.cpp
    PROPERTIES COMPILE_DEFINITIONS ";auto_gen_softmax_v4_kernel=softmax_v4_1;ONE_CORE_DUMP_SIZE=1048576"
)
