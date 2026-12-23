// Compiles the pure-Java decision classes and their tests.
//
// The build machines this repo is checked out on may have a JRE without javac, so this drives
// the JDK's own compiler through javax.tools instead of shelling out to javac.
//
//   java tests/java/Compile.java <outDir> <source.java>...
import javax.tools.JavaCompiler;
import javax.tools.ToolProvider;

public class Compile {
	public static void main(String[] args) throws Exception {
		if (args.length < 2) {
			System.err.println("usage: java Compile.java <outDir> <source.java>...");
			System.exit(2);
		}
		JavaCompiler compiler = ToolProvider.getSystemJavaCompiler();
		if (compiler == null) {
			System.err.println("no compiler in this JRE: run with a JDK");
			System.exit(2);
		}
		String[] opts = new String[args.length + 1];
		opts[0] = "-d";
		opts[1] = args[0];
		System.arraycopy(args, 1, opts, 2, args.length - 1);
		int rc = compiler.run(null, null, null, opts);
		if (rc != 0) System.err.println("compilation failed with " + rc);
		System.exit(rc == 0 ? 0 : 1);
	}
}
