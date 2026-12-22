-- Adapted from LazyVim/starter; Apache-2.0 (see licenses/Apache-2.0-LazyVim.txt).
-- Modified by system-setup: bootstrap comments, plugin setup and local overrides.
-- Bootstraps lazy.nvim (the plugin manager) and loads LazyVim.
-- LazyVim = a maintained Neovim distro: LSP, treesitter, fuzzy finding,
-- file tree, statusline — all preconfigured. We layer small tweaks on top
-- in lua/plugins/. Extras (per-language support) are listed in lazyvim.json.

local lazypath = vim.fn.stdpath("data") .. "/lazy/lazy.nvim"
if not (vim.uv or vim.loop).fs_stat(lazypath) then
  local lazyrepo = "https://github.com/folke/lazy.nvim.git"
  local out = vim.fn.system({ "git", "clone", "--filter=blob:none", "--branch=stable", lazyrepo, lazypath })
  if vim.v.shell_error ~= 0 then
    vim.api.nvim_echo({
      { "Failed to clone lazy.nvim:\n", "ErrorMsg" },
      { out, "WarningMsg" },
      { "\nPress any key to exit..." },
    }, true, {})
    vim.fn.getchar()
    os.exit(1)
  end
end
vim.opt.rtp:prepend(lazypath)

require("lazy").setup({
  spec = {
    -- LazyVim core + its default plugins
    { "LazyVim/LazyVim", import = "lazyvim.plugins" },
    -- our overrides/additions from lua/plugins/*.lua
    { import = "plugins" },
  },
  defaults = { lazy = false, version = false },
  install = { colorscheme = { "catppuccin", "habamax" } },
  checker = { enabled = true, notify = false }, -- silent update checks
  performance = {
    rtp = {
      disabled_plugins = { "gzip", "tarPlugin", "tohtml", "zipPlugin" },
    },
  },
})
