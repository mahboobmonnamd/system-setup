-- Ctrl-h/j/k/l across Neovim splits and tmux panes, only inside tmux (opt-in).
-- Elsewhere LazyVim's own Ctrl-h/j/k/l move between splits.
-- This is the upstream lazy.nvim setup; the tmux side is in stow/tmux.
return {
  {
    "christoomey/vim-tmux-navigator",
    cond = vim.env.TMUX ~= nil,
    cmd = { "TmuxNavigateLeft", "TmuxNavigateDown", "TmuxNavigateUp", "TmuxNavigateRight" },
    keys = {
      { "<C-h>", "<cmd><C-U>TmuxNavigateLeft<cr>", desc = "Go to left split or tmux pane" },
      { "<C-j>", "<cmd><C-U>TmuxNavigateDown<cr>", desc = "Go to lower split or tmux pane" },
      { "<C-k>", "<cmd><C-U>TmuxNavigateUp<cr>", desc = "Go to upper split or tmux pane" },
      { "<C-l>", "<cmd><C-U>TmuxNavigateRight<cr>", desc = "Go to right split or tmux pane" },
    },
  },
}
