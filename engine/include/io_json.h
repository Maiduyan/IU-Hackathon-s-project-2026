// io_json.h — TV1: đọc input.json & ghi output.json.
#pragma once

#include <filesystem>
#include <optional>
#include <string>

#include "types.h"

namespace engine {

// Đọc và kiểm tra input. Trả về std::nullopt nếu file sai định dạng.
// Yêu cầu Fail-Fast: với input hợp lệ phải xong trong < 1ms.
std::optional<ProblemSpec> read_input(const std::filesystem::path& path,
                                      std::string& error);

// Ghi kết quả ra file JSON.
bool write_output(const std::filesystem::path& path, const Solution& solution,
                  std::string& error);

}  // namespace engine
