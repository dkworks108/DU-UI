class Dubant < Formula
  include Language::Python::Virtualenv

  desc "Zero-config localhost & terminal controller for ESP32 robots (Non-Commercial)"
  homepage "https://github.com/dkworks108/DU-UI"
  url "https://files.pythonhosted.org/packages/source/d/du-ui/du-ui-1.0.0.tar.gz"
  sha256 "REPLACE_WITH_PYPI_TARBALL_SHA256"
  license "PolyForm-Noncommercial-1.0.0"

  depends_on "python@3.12"

  def install
    virtualenv_install_with_resources
  end

  test do
    assert_match "dubant 1.0.0", shell_output("#{bin}/dubant --version")
  end
end

