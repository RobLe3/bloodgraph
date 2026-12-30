module Before
  def emit; :before; end
end
module Shared
  def emit; :shared; end
end
class Parent
  def emit; :parent; end
end
class Child < Parent
  include Shared
  def from_include; self.emit(); end
end
class Wrapped < Parent
  prepend Before
  def emit; :wrapped; end
  def from_prepend; self.emit(); end
end
class InheritOnly < Parent
  def from_parent; self.emit(); end
end
class Basic
  def emit; :basic; end
  def direct; self.emit(); end
end
