add_library(ascendc_runtime_obj OBJECT IMPORTED)
set_target_properties(ascendc_runtime_obj PROPERTIES
    IMPORTED_OBJECTS "/mnt/workspace/gitCode/cann/tmp/cann-skills/teams/agent-skills/ascend-kernel/build/ascendc_runtime.cpp.o;/mnt/workspace/gitCode/cann/tmp/cann-skills/teams/agent-skills/ascend-kernel/build/aicpu_rt.cpp.o;/mnt/workspace/gitCode/cann/tmp/cann-skills/teams/agent-skills/ascend-kernel/build/ascendc_elf_tool.c.o"
)
