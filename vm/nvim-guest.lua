-- Lightweight guest editor: compatible with Ubuntu stock Neovim.
vim.g.mapleader = " "
vim.opt.background = "light"
vim.opt.number = true
vim.opt.relativenumber = true
vim.opt.scrolloff = 8
vim.opt.signcolumn = "yes"
vim.opt.ignorecase = true
vim.opt.smartcase = true
vim.cmd("syntax enable")
vim.cmd("filetype plugin indent on")

local function open_lazygit()
  if vim.fn.executable("lazygit") ~= 1 then
    vim.notify("lazygit is not installed", vim.log.levels.ERROR)
    return
  end
  local file = vim.api.nvim_buf_get_name(0)
  local cwd = file ~= "" and vim.fn.fnamemodify(file, ":h") or vim.fn.getcwd()
  if vim.fn.isdirectory(cwd) ~= 1 then cwd = vim.fn.getcwd() end
  vim.cmd("tabnew")
  local buf = vim.api.nvim_get_current_buf()
  local job = vim.fn.termopen({"lazygit"}, {
    cwd = cwd,
    on_exit = function(_, code)
      vim.schedule(function()
        if code == 0 and vim.api.nvim_buf_is_valid(buf) then
          vim.api.nvim_buf_delete(buf, {force = true})
        end
      end)
    end,
  })
  if job > 0 then vim.cmd("startinsert") end
end
vim.keymap.set("n", "<leader>gg", open_lazygit, {desc = "Lazygit"})
